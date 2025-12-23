import json
import asyncio
from fastapi import FastAPI, HTTPException, Request, Query
from aiokafka import AIOKafkaProducer
from src.config import settings
from src.database import db, get_database
from src.models import ServiceTestCreate, ServiceTest, Service, Resource, RelatedEntity, Characteristic

app = FastAPI(title="POC Agent API - CSA Core")
producer = None

@app.on_event("startup")
async def startup_event():
    await db.connect()
    global producer
    producer = AIOKafkaProducer(bootstrap_servers=settings.KAFKA_BOOTSTRAP_SERVERS)
    try:
        await producer.start()
    except Exception as e:
        print(f"Warning: Kafka not available? {e}")
    
    # --- Seed Initial Data (TMF638) ---
    mongo_db = get_database()
    service_collection = mongo_db["service"]
    
    # Check if SERV-99 exists
    existing = await service_collection.find_one({"id": "SERV-99"})
    if not existing:
        print("Seeding initial Service: SERV-99")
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
    await db.close()
    if producer:
        await producer.stop()

# --- Inventory Endpoints (TMF638/639) ---

@app.get("/service/{service_id}", response_model=Service)
async def get_service(service_id: str):
    mongo_db = get_database()
    service = await mongo_db["service"].find_one({"id": service_id})
    if service:
        # Mongo adds _id, we need to map it or ignore it since we use 'id' field
        return Service(**service)
        
    raise HTTPException(status_code=404, detail="Service not found")

@app.get("/resource/{resource_id}", response_model=Resource)
async def get_resource(resource_id: str):
    # For now, keeping Resource mock or we can seed it too. 
    # Let's keep Resource mock simple for now unless requested otherwise, 
    # but the User request focused on Service return to DB.
    if resource_id == "ONT-XYZ":
        return Resource(
            id="ONT-XYZ",
            name="Huawei HG8245",
            serialNumber="HWGM12345678",
            resourceStatus="operative"
        )
    raise HTTPException(status_code=404, detail="Resource not found")

# --- Test Management Endpoints (TMF653) ---

@app.post("/serviceDiagnostics", response_model=ServiceTest)
async def create_service_test(test: ServiceTestCreate):
    # 1. Create instance (Pending)
    test_instance = ServiceTest(
        **test.model_dump(by_alias=True),
        state="pending"
    )
    
    mongo_db = get_database()
    result = await mongo_db["service_test"].insert_one(test_instance.model_dump(by_alias=True))
    test_instance.id = str(result.inserted_id)

    # 2. Push to Kafka
    if producer:
        try:
            msg = test_instance.json(by_alias=True).encode("utf-8")
            await producer.send_and_wait(settings.KAFKA_TOPIC_TEST_REQUESTS, msg)
        except Exception as e:
            raise HTTPException(status_code=500, detail=f"Failed to queue test: {e}")
    else:
        print("Producer not initialized (kafka down?)")

    return test_instance

@app.get("/serviceDiagnostics", response_model=list[ServiceTest])
async def list_service_tests(
    state: str = Query(None),
    related_service_id: str = Query(None, alias="relatedService.id")
):
    mongo_db = get_database()
    query = {}
    if state:
        query["state"] = state
    if related_service_id:
        query["relatedService.id"] = related_service_id
    
    cursor = mongo_db["service_test"].find(query)
    results = []
    async for doc in cursor:
        doc["id"] = str(doc.pop("_id")) # Convert ObjectId to str
        results.append(ServiceTest(**doc))
    
    return results
