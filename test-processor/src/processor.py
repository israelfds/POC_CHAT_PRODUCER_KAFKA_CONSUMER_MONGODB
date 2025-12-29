import asyncio
import json
import httpx
import traceback
from aiokafka import AIOKafkaConsumer
from bson import ObjectId
from datetime import datetime, timezone

from src.config import settings
from src.database import db, get_database
from src.models import ServiceTest, TestMeasure, MeasureValue

# =============================================================================
# Funções Auxiliares (Modularização para clareza)
# =============================================================================

async def _buscar_dados_inventario(related_service_id: str):
    """
    Simula uma consulta ao sistema de inventário (via API Ingestion).
    Retorna o serial do equipamento se encontrado.
    """
    print(f">>> [Inventário] Buscando dados do serviço: {related_service_id}")
    async with httpx.AsyncClient() as client:
        # 1. Buscar Serviço para descobrir qual é o recurso (equipamento)
        svc_resp = await client.get(f"{settings.API_URL}/service/{related_service_id}")
        if svc_resp.status_code != 200:
            print(f"ERRO: Serviço {related_service_id} não encontrado no inventário.")
            return None
        
        svc_data = svc_resp.json()
        
        # Simplificação: Pega o primeiro recurso encontrado
        if not svc_data.get("resourceRelationship"):
            print("ERRO: Serviço sem recursos vinculados.")
            return None
            
        resource_id = svc_data["resourceRelationship"][0]["id"]
        
        # 2. Buscar detalhes do recurso
        res_resp = await client.get(f"{settings.API_URL}/resource/{resource_id}")
        if res_resp.status_code != 200:
            print(f"ERRO: Recurso {resource_id} não encontrado.")
            return None
            
        res_data = res_resp.json()
        print(f">>> [Inventário] Hardware encontrado: {res_data.get('name')} (Serial: {res_data.get('serialNumber')})")
        return res_data

async def _executar_teste_simulado():
    """
    Simula a execução física de um teste na rede (ex: ping, perda óptica).
    Lê o estado da 'simulation_state' no Mongo para decidir o valor.
    """
    print(">>> [Hardware] Iniciando medição de sinal óptico...")
    await asyncio.sleep(2) # Simula o tempo de comando

    # Ler estado da simulação
    mongo_db = get_database()
    sim_config = await mongo_db["simulation_state"].find_one({"_id": "sim_config"})
    
    is_broken = False
    if sim_config and "is_broken" in sim_config:
        is_broken = sim_config["is_broken"]
    
    if is_broken:
        valor_dbm = "-32.0"
        print(">>> [Simulação] Estado QUEBRADO detectado. Gerando sinal ruim.")
    else:
        valor_dbm = "-22.5"
        print(">>> [Simulação] Estado NORMAL detectado. Gerando sinal bom.")
    
    # Gera um valor simulado
    return TestMeasure(
        metricName="Sinal_Optico",
        unitOfMeasure="dBm",
        value=MeasureValue(value=valor_dbm, valueType="float"),
        ruleViolation=[]
    )

async def _salvar_resultados(test_id: str, service_id: str, measure: TestMeasure):
    """
    Salva os resultados no banco de dados.
    Atualiza tanto o histórico do teste quanto o estado atual do serviço (TMF638).
    """
    mongo_db = get_database()
    timestamp_agora = datetime.now(timezone.utc).isoformat()
    
    # 1. Atualizar o Teste (Histórico)
    # Muda estado para 'completed' e salva métricas
    await mongo_db["service_test"].update_one(
        {"_id": ObjectId(test_id)},
        {
            "$set": {
                "state": "completed",
                "endDateTime": timestamp_agora,
                "testMeasure": [measure.model_dump()]
            }
        }
    )
    print(f">>> [Persistência] Teste {test_id} finalizado e salvo.")
    
    # 2. Atualizar o Serviço (Inventário TMF638)
    # O serviço fica "ciente" do resultado do último teste
    await mongo_db["service"].update_one(
        {"id": service_id},
        {
            "$set": {
                "serviceCharacteristic": [
                    {
                        "name": "last_test_result", 
                        "value": f"{measure.value.value} {measure.unitOfMeasure}",
                        "@type": "String"
                    },
                    {
                        "name": "last_test_date",
                        "value": timestamp_agora,
                         "@type": "String"
                    }
                ]
            }
        }
    )
    print(f">>> [Persistência] Serviço {service_id} atualizado com último resultado.")


# =============================================================================
# Lógica Principal do Worker
# =============================================================================

async def process_message(msg_value: bytes):
    """
    Função principal que orquestra o processamento de uma mensagem Kafka.
    """
    try:
        # 1. Ler mensagem do Kafka
        data = json.loads(msg_value.decode("utf-8"))
        
        # Validar dados básicos
        test_req = ServiceTest(**data)
        if not test_req.id or not test_req.relatedService:
            print("ERRO: Mensagem inválida (sem ID ou Service). Ignorando.")
            return

        print(f"\n=== Processando Teste {test_req.id} ===")
        
        # 2. Enriquecimento (Buscar dados técnicos)
        inventory_data = await _buscar_dados_inventario(test_req.relatedService.id)
        if not inventory_data:
            return # Falha no inventário encerra o teste por enquanto
            
        # 3. Execução (Fazer o trabalho pesado)
        resultado = await _executar_teste_simulado()
        
        # 4. Persistência (Salvar tudo)
        await _salvar_resultados(test_req.id, test_req.relatedService.id, resultado)
        
        print(f"=== Fim do Teste {test_req.id} ===\n")

    except Exception as e:
        print(f"ERRO CRÍTICO no processamento: {e}")
        traceback.print_exc()

async def consume():
    """Conecta no Kafka e entra em loop infinito consumindo mensagens."""
    await db.connect()
    
    # Configuração do Consumidor Kafka
    consumer = AIOKafkaConsumer(
        settings.KAFKA_TOPIC_TEST_REQUESTS,
        bootstrap_servers=settings.KAFKA_BOOTSTRAP_SERVERS,
        group_id="test_processor_group"
    )
    
    await consumer.start()
    try:
        print(">>> Processor (Worker) iniciado. Aguardando mensagens do Kafka...")
        async for msg in consumer:
            await process_message(msg.value)
    finally:
        await consumer.stop()
        await db.close()

async def consume_with_retry():
    """Wrapper para tentar conectar no Kafka persistentemente."""
    while True:
        try:
             await consume()
             break # Se sair do consume (sem erro, o que é raro no loop infinito), encerra.
        except Exception as e:
             print(f"ERRO: Falha ao conectar no Kafka ({e}). Tentando novamente em 5s...")
             await asyncio.sleep(5)

if __name__ == "__main__":
    asyncio.run(consume_with_retry())
