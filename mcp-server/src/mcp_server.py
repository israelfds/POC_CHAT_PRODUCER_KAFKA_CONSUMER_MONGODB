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
    Busca resultados de testes JÁ CONCLUÍDOS ou em ANDAMENTO para um serviço.
    
    Args:
        service_id: O ID do serviço a consultar.
    """
    print(f">>> [MCP] IA solicitou resultados para {service_id}")
    
    url = f"{API_URL}/serviceDiagnostics"
    params = {
        "relatedService.id": service_id,
        # REMOVIDO FILTRO "state": "completed" para ver todos
    }
    
    async with httpx.AsyncClient() as client:
        try:
            resp = await client.get(url, params=params)
            
            if resp.status_code == 200:
                data = resp.json()
                if not data:
                    return f"Nenhum teste encontrado para o Serviço {service_id}."
                
                # Pega o último resultado da lista (o mais recente)
                latest = data[-1]
                state = latest.get("state", "unknown")
                
                if state not in ["completed", "failed"]:
                    return f"Teste ID: {latest['id']} está com status: {state}. Por favor, AGUARDE o término."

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

@mcp.tool()
async def reboot_equipment(service_id: str) -> str:
    """
    Envia um comando de Reinicialização (Reboot) para o equipamento do cliente.
    Use esta ferramenta quando:
    - O diagnóstico não indica problemas físicos (Sinal BOM), mas o cliente relata lentidão/travamento.
    - Você quer tentar uma solução paliativa rápida ("Limpar memória").
    
    Args:
        service_id: O ID do serviço (ex: "SERV-99").
    """
    print(f">>> [MCP] IA solicitou REBOOT para {service_id}")
    async with httpx.AsyncClient() as client:
        try:
            # 1. Descobrir o Recurso do Serviço
            svc_resp = await client.get(f"{API_URL}/service/{service_id}")
            if svc_resp.status_code != 200:
                return "Erro: Serviço não encontrado para reboot."
            
            svc_data = svc_resp.json()
            if not svc_data.get("resourceRelationship"):
                 return "Erro: Nenhum equipamento vinculado a este serviço."
            
            # Pega o ID do recurso (ex: ONT-XYZ)
            resource_id = svc_data["resourceRelationship"][0]["id"]
            
            # 2. Enviar comando de Reboot
            reboot_resp = await client.post(f"{API_URL}/resource/{resource_id}/reboot")
            
            if reboot_resp.status_code == 200:
                return f"Comando de Reboot enviado com sucesso para {resource_id}. O equipamento deve voltar em 2 minutos."
            else:
                return f"Falha no comando de reboot: {reboot_resp.text}"
                
        except Exception as e:
             return f"Erro ao processar reboot: {e}"

@mcp.tool()
async def analyze_signal_history(service_id: str) -> str:
    """
    Analisa o histórico de sinais dos últimos testes.
    Use esta ferramenta quando:
    - O teste atual parece normal, mas o cliente insiste que "piorou".
    - Você quer identificar tendências de degradação (sinal ficando fraco ao longo do tempo).
    
    Retorna uma lista resumida dos últimos níveis de sinal encontrados.
    
    Args:
        service_id: O ID do serviço (ex: "SERV-99").
    """
    print(f">>> [MCP] IA solicitou Histórico de Sinais para {service_id}")
    async with httpx.AsyncClient() as client:
        try:
             # Chama nosso endpoint de histórico
             resp = await client.get(f"{API_URL}/serviceDiagnostics/history", params={"service_id": service_id, "limit": 5})
             
             if resp.status_code == 200:
                 data = resp.json()
                 count = data.get("history_count", 0)
                 if count == 0:
                     return "Sem histórico recente de testes para análise."
                 
                 history_str = "\n".join([f"- {item['date']}: {item['signal_optical']} dBm" for item in data['data']])
                 return f"Histórico dos últimos {count} testes:\n{history_str}\n(Compare os valores para ver se houve queda brusca)."
             else:
                 return f"Erro ao buscar histórico: {resp.text}"
        except Exception as e:
            return f"Erro de conexão: {e}"

@mcp.tool()
async def wait(seconds: int) -> str:
    """
    Pausa a execução por um determinado tempo.
    Use isso APÓS solicitar um teste ou reboot, para dar tempo de processar.
    
    Args:
        seconds: Tempo em segundos para esperar (recomenda-se 5 a 10 para testes).
    """
    print(f">>> [MCP] Aguardando {seconds} segundos...")
    await asyncio.sleep(seconds)
    return f"Aguardei {seconds} segundos."

# =============================================================================
# Helper de Metadados (Para Descoberta Dinâmica)
# =============================================================================

async def list_tools_schema() -> str:
    """
    Retorna o SCHEMA das ferramentas disponíveis em formato JSON.
    Isso permite que o Agente IA 'aprenda' o que pode fazer dinamicamente.
    """
    import json
    
    tools = [
        {
            "name": "check_connectivity",
            "signature": "service_id: str, priority: str = 'medium'",
            "description": "Rodar teste de conexão em tempo real.",
            "persona_text": "Vou rodar um teste rápido na sua linha."
        },
        {
            "name": "get_test_results",
            "signature": "service_id: str",
            "description": "Ver resultados (Concluídos ou Pendentes).",
            "persona_text": "Traduzir o resultado técnico para linguagem simples"
        },
        {
            "name": "analyze_signal_history",
            "signature": "service_id: str",
            "description": "Consultar histórico de sinais anteriores.",
            "persona_text": "Vou olhar seu histórico dos últimos dias."
        },
        {
            "name": "reboot_equipment",
            "signature": "service_id: str",
            "description": "Reiniciar o equipamento do cliente.",
            "persona_text": "Vou reiniciar seu modem remotamente. Isso leva uns 2 minutos."
        },
        {
            "name": "wait",
            "signature": "seconds: int",
            "description": "Aguardar um tempo (usar após iniciar testes/reboot).",
            "persona_text": "Vou aguardar um momento..."
        }
    ]
    return json.dumps(tools, indent=2, ensure_ascii=False)

if __name__ == "__main__":
    # Inicia o servidor MCP
    mcp.run()
