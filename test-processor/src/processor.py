import asyncio
import json
import httpx
from aiokafka import AIOKafkaConsumer
from bson import ObjectId
from datetime import datetime, timezone

from src.config import settings
from src.database import db, get_database
from src.models import ServiceTest, TestMeasure, MeasureValue

async def process_message(msg_value: bytes):
    try:
        data = json.loads(msg_value.decode("utf-8"))
        print(f"Received request: {data}")
        
        # 1. Deserialize / Normalize
        # In a real system, we might switch logic based on @type
        test_req = ServiceTest(**data)
        test_id = test_req.id
        related_service_id = test_req.relatedService.id
        
        if not test_id:
            print("Error: No ID in test request")
            return

        print(f"Processing Test {test_id} for Service {related_service_id}")

        # 2. Consult Inventory (Enrichment)
        async with httpx.AsyncClient() as client:
            # Get Service
            svc_resp = await client.get(f"{settings.API_URL}/service/{related_service_id}")
            if svc_resp.status_code != 200:
                print(f"Service {related_service_id} not found")
                return
            
            svc_data = svc_resp.json()
            # Find RFS/Resource
            resource_id = None
            if "resourceRelationship" in svc_data and svc_data["resourceRelationship"]:
                # Simplification: Take first resource
                resource_id = svc_data["resourceRelationship"][0]["id"]
            
            if not resource_id:
                print("No resource linked to service")
                # Could update test state to 'failed'
                return

            # Get Resource
            res_resp = await client.get(f"{settings.API_URL}/resource/{resource_id}")
            if res_resp.status_code != 200:
                print(f"Resource {resource_id} not found")
                return
            
            res_data = res_resp.json()
            serial = res_data.get("serialNumber")
            print(f"Targeting Hardware: {res_data.get('name')} (Serial: {serial})")

        # 3. Simulate Execution
        print("Executing connectivity test...")
        await asyncio.sleep(2) # Simulation
        
        # 4. Generate Result (Normalization of Result)
        # We produce a standardized metric block
        measure = TestMeasure(
            metricName="Sinal_Optico",
            unitOfMeasure="dBm",
            value=MeasureValue(value="-22.5", valueType="float"),
            ruleViolation=[]
        )
        
        # 5. Persist Service Test (Historical)
        mongo_db = get_database()
        update_result = await mongo_db["service_test"].update_one(
            {"_id": ObjectId(test_id)},
            {
                "$set": {
                    "state": "completed",
                    "endDateTime": datetime.now(timezone.utc).isoformat(),
                    "testMeasure": [measure.model_dump()]
                }
            }
        )
        print(f"Test {test_id} completed. Updated: {update_result.modified_count}")
        
        # 6. Update Service Inventory (TMF638 State)
        # We assume related_service_id is the key (id="SERV-99")
        service_update = await mongo_db["service"].update_one(
            {"id": related_service_id},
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
                            "value": datetime.now(timezone.utc).isoformat(),
                             "@type": "String"
                        }
                    ]
                }
            }
        )
        print(f"Service {related_service_id} updated with new characteristics. modified: {service_update.modified_count}")

    except Exception as e:
        print(f"Error processing message: {e}")
        import traceback
        traceback.print_exc()

async def consume():
    await db.connect()
    consumer = AIOKafkaConsumer(
        settings.KAFKA_TOPIC_TEST_REQUESTS,
        bootstrap_servers=settings.KAFKA_BOOTSTRAP_SERVERS,
        group_id="test_processor_group"
    )
    await consumer.start()
    try:
        print("Processor started, listening...")
        # Consume messages
        async for msg in consumer:
            await process_message(msg.value)
    finally:
        await consumer.stop()
        await db.close()

if __name__ == "__main__":
    asyncio.run(consume())
