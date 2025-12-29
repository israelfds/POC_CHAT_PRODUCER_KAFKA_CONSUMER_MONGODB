from fastapi import APIRouter, HTTPException, Query, Request
from src.models import ServiceTest, ServiceTestCreate
from src.database import get_database
from src.config import settings

router = APIRouter()

@router.post("", response_model=ServiceTest)
async def create_service_test(test: ServiceTestCreate, request: Request):
    """
    Inicia um novo teste de diagnóstico.
    Fluxo:
    1. Salva o pedido no banco com estado 'pending' (Pendente).
    2. Envia mensagem para o Kafka para ser processado pelo Worker.
    3. Retorna imediatamente para o usuário (Assíncrono).
    """
    # 1. Preparar o objeto do teste (estado inicial Pending)
    test_instance = ServiceTest(
        **test.model_dump(by_alias=True),
        state="pending"
    )
    
    # 2. Salvar no MongoDB
    mongo_db = get_database()
    result = await mongo_db["service_test"].insert_one(test_instance.model_dump(by_alias=True))
    
    # Atualizar o objeto com o ID gerado pelo banco
    test_instance.id = str(result.inserted_id)

    # 3. Enviar para Fila (Kafka)
    # Acessa o producer via app.state
    producer = getattr(request.app.state, "producer", None)
    
    if producer:
        try:
            # Converte para JSON e envia
            msg = test_instance.json(by_alias=True).encode("utf-8")
            # Use send() instead of send_and_wait() for high throughput (fire and forget pattern)
            await producer.send(settings.KAFKA_TOPIC_TEST_REQUESTS, msg)
        except Exception as e:
            # Não falha a request se o Kafka falhar, mas loga o erro (ou raise 500 se for crítico)
            # Aqui mantemos a lógica original: raise HTTP 500
            raise HTTPException(status_code=500, detail=f"Erro ao enfileirar teste: {e}")
    else:
        print("ATENÇÃO: Produtor Kafka não está pronto. O teste foi salvo mas não será processado.")

    return test_instance

@router.get("", response_model=list[ServiceTest])
async def list_service_tests(
    state: str = Query(None),
    related_service_id: str = Query(None, alias="relatedService.id")
):
    """
    Lista testes existentes.
    Pode filtrar por estado (ex: completed) ou ID do serviço.
    """
    mongo_db = get_database()
    
    # Construir filtro de busca
    query = {}
    if state:
        query["state"] = state
    if related_service_id:
        query["relatedService.id"] = related_service_id
    
    # Buscar no banco
    cursor = mongo_db["service_test"].find(query)
    results = []
    
    async for doc in cursor:
        doc["id"] = str(doc.pop("_id")) # Converter ID do Mongo para texto
        results.append(ServiceTest(**doc))
    
    return results

@router.get("/history")
async def get_test_history(service_id: str = Query(..., alias="service_id"), limit: int = 5):
    """
    Endpoint Especial: Histórico de Sinais.
    Retorna os últimos N testes concluídos para análise de tendência (degradação).
    """
    mongo_db = get_database()
    
    # Busca testes concluídos, ordenados por data (decrescente)
    cursor = mongo_db["service_test"].find(
        {"relatedService.id": service_id, "state": "completed"}
    ).sort("endDateTime", -1).limit(limit)
    
    history = []
    async for doc in cursor:
        # Extrai apenas o valor do sinal óptico para simplificar a análise da IA
        measure_val = "N/A"
        if "testMeasure" in doc:
             for m in doc["testMeasure"]:
                 if m["metricName"] == "Sinal_Optico":
                     measure_val = m["value"]["value"]
        
        history.append({
            "date": doc.get("endDateTime"),
            "signal_optical": measure_val
        })
        
    return {
        "service_id": service_id,
        "history_count": len(history),
        "data": history
    }

@router.post("/simulation/reset")
async def reset_simulation():
    """
    Endpoint de Debug: Reseta o estado da simulação para 'quebrado'.
    Uso: Chamado pelo botão de Reset ou no início do chat.
    """
    mongo_db = get_database()
    await mongo_db["simulation_state"].update_one(
        {"_id": "sim_config"},
        {"$set": {"is_broken": True}},
        upsert=True
    )
    return {"status": "broken", "message": "Simulação resetada: Sinal agora está RUIM (-32 dBm)."}
