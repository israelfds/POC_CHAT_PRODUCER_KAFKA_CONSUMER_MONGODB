from motor.motor_asyncio import AsyncIOMotorClient
from src.config import settings

class Database:
    client: AsyncIOMotorClient = None

    async def connect(self):
        self.client = AsyncIOMotorClient(settings.MONGO_URI)
        print(f"Connected to MongoDB at {settings.MONGO_URI}")

    async def close(self):
        if self.client:
            self.client.close()

db = Database()

def get_database():
    return db.client[settings.MONGO_DB_NAME]
