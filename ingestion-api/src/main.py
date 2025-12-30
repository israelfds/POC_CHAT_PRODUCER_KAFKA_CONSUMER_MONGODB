import json
import asyncio
from fastapi import FastAPI
from aiokafka import AIOKafkaProducer
from src.config import settings
from src.database import db, get_database

# Importação dos Modelos necessários para o Seed
from src.models import (
    Service, 
    RelatedEntity, 
    Characteristic
)

# Importação das Rotas
from src.routes import service, resource, diagnostics

# Inicialização da API (Framework FastAPI)
app = FastAPI(title="POC Agent API - Núcleo de Ingestão")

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
    # Armazenamos o producer no state do app para acesso global seguro
    retries = 0
    max_retries = 10
    
    while retries < max_retries:
        try:
            print(f">>> Tentando conectar ao Kafka (Tentativa {retries+1}/{max_retries})...")
            producer = AIOKafkaProducer(bootstrap_servers=settings.KAFKA_BOOTSTRAP_SERVERS)
            await producer.start()
            app.state.producer = producer
            print(">>> Kafka Conectado com Sucesso!")
            break
        except Exception as e:
            print(f"ATENÇÃO: Falha ao conectar ao Kafka: {e}")
            retries += 1
            await asyncio.sleep(2)
    
    if retries == max_retries:
        print(">>> ERRO CRÍTICO: Não foi possível conectar ao Kafka após várias tentativas.")
        app.state.producer = None
    
    # 3. Criar Dados Iniciais (Seed)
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
    
    producer = getattr(app.state, "producer", None)
    if producer:
        await producer.stop()

# -----------------------------------------------------------------------------
# Inclusão dos Routers
# -----------------------------------------------------------------------------
app.include_router(service.router, prefix="/service", tags=["Service"])
app.include_router(resource.router, prefix="/resource", tags=["Resource"])
app.include_router(diagnostics.router, prefix="/serviceDiagnostics", tags=["Diagnostics"])
