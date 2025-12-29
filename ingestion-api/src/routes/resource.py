import asyncio
from fastapi import APIRouter, HTTPException
from src.models import Resource

router = APIRouter()

@router.get("/{resource_id}", response_model=Resource)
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

@router.post("/{resource_id}/reboot")
async def reboot_resource(resource_id: str):
    """
    Simula uma ação de Restart/Reboot no equipamento.
    Essa ação é direta (síncrona para simplificação) mas simula um delay de rede.
    """
    print(f">>> Recebido comando de REBOOT para {resource_id}")
    
    # 1. Validação simples: o recurso existe?
    if resource_id != "ONT-XYZ":
         raise HTTPException(status_code=404, detail="Recurso não encontrado para reboot")

    # 2. Simula tempo de execução do comando no equipamento
    await asyncio.sleep(2)
    
    # 3. Atualiza estado da simulação para "Consertado"
    from src.database import get_database
    mongo_db = get_database()
    await mongo_db["simulation_state"].update_one(
        {"_id": "sim_config"},
        {"$set": {"is_broken": False}},
        upsert=True
    )
    
    print(f">>> REBOOT do {resource_id} realizado com sucesso. Simulação: Consertado.")
    
    return {
        "status": "success", 
        "message": f"Comando de reboot enviado para {resource_id}. Aguarde 2 minutos para estabilização."
    }
