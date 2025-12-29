from fastapi import APIRouter, HTTPException
from src.database import get_database
from src.models import Service

router = APIRouter()

@router.get("/{service_id}", response_model=Service)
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
