from mcp.server.fastmcp import FastMCP
import httpx
import asyncio

import os

# =============================================================================
# Configuração do Servidor MCP
# =============================================================================
# MCP (Model Context Protocol) é o padrão que permite que a IA "veja" e "use"
# nossos sistemas. Este arquivo define as FERRAMENTAS (Tools) que a IA pode chamar.

mcp = FastMCP("POC Agent")
API_URL = os.getenv("API_URL", "http://localhost:8000")

# =============================================================================
# Ferramentas Disponíveis para a IA
# =============================================================================

@mcp.tool()
async def check_connectivity(service_id: str, priority: str = "medium") -> str:
    """
    Executa um teste de conectividade para um serviço específico.
    Use esta ferramenta quando o usuário pedir para verificar, testar ou diagnosticar um serviço.
    
    Args:
        service_id: O ID do serviço (ex: "SERV-99").
        priority: Prioridade do pedido (low, medium, high).
    """
    print(f">>> [MCP] IA solicitou teste para {service_id}")
    
    url = f"{API_URL}/serviceDiagnostics"
    payload = {
        "name": f"Teste solicitado via IA para {service_id}",
        "mode": "ONDEMAND",
        "@type": "ConnectivityTest",
        "relatedService": {
            "id": service_id,
            "@referredType": "Service"
        },
        "characteristic": [
            {
                "name": "ai_request_priority",
                "value": priority,
                "@type": "StringCharacteristic"
            }
        ]
    }
    
    async with httpx.AsyncClient() as client:
        try:
            # Envia o pedido para a Ingestion API
            resp = await client.post(url, json=payload)
            
            if resp.status_code == 200:
                data = resp.json()
                return f"Teste iniciado com sucesso. ID: {data.get('id')}. Status atual: {data.get('state')}"
            else:
                return f"Falha ao iniciar teste. Erro da API: {resp.text}"
        except Exception as e:
            return f"Erro de conexão com a API: {e}"

@mcp.tool()
async def get_test_results(service_id: str) -> str:
    """
    Busca resultados de testes JÁ CONCLUÍDOS para um serviço.
    Use esta ferramenta para saber se um teste terminou e qual foi o resultado.
    
    Args:
        service_id: O ID do serviço a consultar.
    """
    print(f">>> [MCP] IA solicitou resultados para {service_id}")
    
    url = f"{API_URL}/serviceDiagnostics"
    params = {
        "relatedService.id": service_id,
        "state": "completed"
    }
    
    async with httpx.AsyncClient() as client:
        try:
            resp = await client.get(url, params=params)
            
            if resp.status_code == 200:
                data = resp.json()
                if not data:
                    return f"Nenhum teste concluído encontrado para o Serviço {service_id}."
                
                # Pega o último resultado da lista (o mais recente)
                latest = data[-1]
                measures = latest.get("testMeasure", [])
                
                # Formata a string de resposta para a IA entender fácil
                measure_str = ", ".join([f"{m['metricName']}: {m['value']['value']} {m['unitOfMeasure']}" for m in measures])
                
                return f"Teste Concluído.\nID: {latest['id']}\nData: {latest.get('endDateTime')}\nResultado Técnico: {measure_str}"
            else:
                return f"Erro ao buscar resultados: {resp.text}"
        except Exception as e:
            return f"Erro de conexão: {e}"

@mcp.tool()
async def get_service_details(service_id: str) -> str:
    """
    Busca detalhes técnicos cadastrais de um serviço.
    
    Args:
        service_id: O ID do serviço (ex: "SERV-99").
    """
    async with httpx.AsyncClient() as client:
        try:
            resp = await client.get(f"{API_URL}/service/{service_id}")
            if resp.status_code == 200:
                return str(resp.json())
            else:
                return f"Serviço não encontrado: {resp.text}"
        except Exception as e:
            return f"Erro de conexão: {e}"

if __name__ == "__main__":
    # Inicia o servidor MCP
    mcp.run()
