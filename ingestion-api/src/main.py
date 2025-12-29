import json
import asyncio
from fastapi import FastAPI, HTTPException, Request, Query
from aiokafka import AIOKafkaProducer
from src.config import settings
from src.database import db, get_database

# Importação dos Modelos de Dados (Definição dos formatos JSON)
from src.models import (
    ServiceTestCreate, 
    ServiceTest, 
    Service, 
    Resource, 
    RelatedEntity, 
    Characteristic
)

# Inicialização da API (Framework FastAPI)
app = FastAPI(title="POC Agent API - Núcleo de Ingestão")

# Variável global para o produtor Kafka (Fila de mensagens)
producer = None

# -----------------------------------------------------------------------------
# Eventos de Ciclo de Vida (Startup e Shutdown)
# -----------------------------------------------------------------------------

@app.on_event("startup")
async def startup_event():
    """
    Executado quando a API inicia.
    1. Conecta no Banco de Dados (MongoDB).
    2. Conecta no Kafka (Fila).
    3. Cria dados iniciais se necessário (Seed).
    """
    print(">>> Iniciando API...")
    
    # 1. Conectar ao Banco
    await db.connect()
    
    # 2. Conectar ao Kafka
    global producer
    try:
        producer = AIOKafkaProducer(bootstrap_servers=settings.KAFKA_BOOTSTRAP_SERVERS)
        await producer.start()
        print(">>> Kafka Conectado com Sucesso!")
    except Exception as e:
        print(f"ATENÇÃO: Não foi possível conectar ao Kafka. Erro: {e}")
    
    # 3. Criar Dados Iniciais (Seed)
    # Isso garante que o serviço 'SERV-99' exista no banco para testes.
    await seed_initial_data()

async def seed_initial_data():
    """Cria o serviço SERV-99 no banco se ele não existir."""
    mongo_db = get_database()
    service_collection = mongo_db["service"]
    
    existing = await service_collection.find_one({"id": "SERV-99"})
    if not existing:
        print(">>> Criando serviço de exemplo: SERV-99")
        seed_service = Service(
            id="SERV-99",
            name="Banda Larga Premium",
            state="active",
            serviceType="CFS",
            resourceRelationship=[
                RelatedEntity(id="ONT-XYZ", referredType="Resource")
            ],
            serviceCharacteristic=[
                Characteristic(name="Health", value="Unknown")
            ]
        )
        await service_collection.insert_one(seed_service.model_dump())

@app.on_event("shutdown")
async def shutdown_event():
    """Executado quando a API desliga. Fecha conexões."""
    print(">>> Desligando API...")
    await db.close()
    if producer:
        await producer.stop()

# -----------------------------------------------------------------------------
# Endpoints de Inventário (Consulta de Dados)
# -----------------------------------------------------------------------------

@app.get("/service/{service_id}", response_model=Service)
async def get_service(service_id: str):
    """
    Busca detalhes de um Serviço pelo ID.
    Exemplo: /service/SERV-99
    """
    mongo_db = get_database()
    service = await mongo_db["service"].find_one({"id": service_id})
    
    if service:
        return Service(**service)
        
    raise HTTPException(status_code=404, detail="Serviço não encontrado")

@app.get("/resource/{resource_id}", response_model=Resource)
async def get_resource(resource_id: str):
    """
    Busca detalhes de um Recurso (Equipamento) pelo ID.
    Exemplo: /resource/ONT-XYZ
    Nota: Dados simulados (Mock) para simplificar.
    """
    if resource_id == "ONT-XYZ":
        return Resource(
            id="ONT-XYZ",
            name="Huawei HG8245",
            serialNumber="HWGM12345678",
            resourceStatus="operative"
        )
    raise HTTPException(status_code=404, detail="Recurso não encontrado")

# -----------------------------------------------------------------------------
# Endpoints de Ação no Recurso (Novidade)
# -----------------------------------------------------------------------------

@app.post("/resource/{resource_id}/reboot")
async def reboot_resource(resource_id: str):
    """
    Simula uma ação de Restart/Reboot no equipamento.
    Essa ação é direta (síncrona para simplificação) mas simula um delay de rede.
    """
    print(f">>> Recebido comando de REBOOT para {resource_id}")
    
    # 1. Validação simples: o recurso existe?
    # (Reaproveitamos logica de mock para simplificar)
    if resource_id != "ONT-XYZ":
         raise HTTPException(status_code=404, detail="Recurso não encontrado para reboot")

    # 2. Simula tempo de execução do comando no equipamento
    await asyncio.sleep(2)
    
    print(f">>> REBOOT do {resource_id} realizado com sucesso.")
    
    return {
        "status": "success", 
        "message": f"Comando de reboot enviado para {resource_id}. Aguarde 2 minutos para estabilização."
    }

# -----------------------------------------------------------------------------
# Endpoints de Diagnóstico (Execução de Testes)
# -----------------------------------------------------------------------------

@app.post("/serviceDiagnostics", response_model=ServiceTest)
async def create_service_test(test: ServiceTestCreate):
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
    if producer:
        try:
            # Converte para JSON e envia
            msg = test_instance.json(by_alias=True).encode("utf-8")
            await producer.send_and_wait(settings.KAFKA_TOPIC_TEST_REQUESTS, msg)
            print(f">>> Teste {test_instance.id} enviado para fila Kafka.")
        except Exception as e:
            raise HTTPException(status_code=500, detail=f"Erro ao enfileirar teste: {e}")
    else:
        print("ATENÇÃO: Produtor Kafka não está pronto. O teste foi salvo mas não será processado.")

    return test_instance

@app.get("/serviceDiagnostics", response_model=list[ServiceTest])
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

@app.get("/serviceDiagnostics/history")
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
