import requests
import json
import time
import re
import subprocess

# Configuração da LLM (Inteligência Artificial)
# Nota: Esses IPs e Chaves são para o ambiente de testes local.
LLM_API_URL = "http://192.168.0.100/v1/chat/completions"
API_KEY = "ugQQhZ3YWMTvHA0w9l2PtHHOB0Ugt7JWyaSrK80v6GrcFbKSmoV4ShfMZuJ95Rfu"

# =============================================================================
# Helper: Conexão com MCP Server (Via Docker)
# =============================================================================

def _executar_ferramenta_mcp(nome_ferramenta, args):
    """
    Executa uma ferramenta MCP rodando o código Python DIRETAMENTE dentro do container MCP.
    Isso garante que estamos usando a lógica centralizada no mcp-server.
    """
    # Monta o comando Python para rodar lá dentro
    # Ex: asyncio.run(check_connectivity(service_id='SERV-99'))
    python_cmd = (
        f"import asyncio; "
        f"from src.mcp_server import {nome_ferramenta}; "
        f"print(asyncio.run({nome_ferramenta}(**{args})))"
    )
    
    cmd = [
        "docker", "exec", "poc_agent-mcp-1",
        "python", "-c", python_cmd
    ]
    
    try:
        # Executa o comando no terminal do container
        resultado = subprocess.run(cmd, capture_output=True, text=True)
        if resultado.returncode == 0:
            # Retorna o que o script imprimiu (stdout)
            # Removemos linhas de log que não sejam a resposta final
            # Filtramos linhas de debug do próprio MCP (iniciadas com >>>)
            output = resultado.stdout.strip()
            lines = [l for l in output.split('\n') if not l.strip().startswith('>>>')]
            return "\n".join(lines) if lines else "Sem retorno"
        else:
            return f"Erro na execução MCP: {resultado.stderr}"
    except Exception as e:
        return f"Erro ao chamar Docker: {e}"

# =============================================================================
# Definição das Ferramentas (Tools)
# =============================================================================

def run_connectivity_test(service_id, priority="medium"):
    """Inicia um teste de conectividade via MCP."""
    return _executar_ferramenta_mcp(
        "check_connectivity", 
        {"service_id": service_id, "priority": priority}
    )

def check_test_results(service_id):
    """Verifica resultados via MCP."""
    return _executar_ferramenta_mcp(
        "get_test_results", 
        {"service_id": service_id}
    )

# =============================================================================
# Lógica do Agente (Conversa com a LLM)
# =============================================================================

SYSTEM_PROMPT = """Você é um Assistente de Diagnóstico de Rede. 
Você tem acesso às seguintes ferramentas (via MCP):

1. run_connectivity_test(service_id: str, priority: str = "medium")
   - Use para INICIAR um novo teste.
   
2. check_test_results(service_id: str)
   - Use para VERIFICAR se um teste terminou e ver o resultado.

Quando o usuário pedir ajuda:
1. Decida qual ferramenta usar.
2. Retorne APENAS um JSON neste formato:
   {"tool": "nome_da_tool", "args": {"arg": "valor"}}
3. Eu vou colar o resultado para você, e então você dá a resposta final.
"""

def chat_with_agent(user_prompt):
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": user_prompt}
    ]

    headers = {
        "Authorization": f"Bearer {API_KEY}",
        "Content-Type": "application/json"
    }

    print(f"Usuário: {user_prompt}")

    # Loop de conversação (Máximo 3 turnos para evitar loops infinitos)
    for _ in range(3):
        print(">> Chamando LLM (Cérebro)...")
        payload = {
            "model": "Qwen/Qwen2-VL-7B-Instruct-AWQ",
            "messages": messages,
            "temperature": 0.1 # Temperatura baixa para garantir JSON correto
        }
        
        try:
            resp = requests.post(LLM_API_URL, headers=headers, json=payload)
            resp_data = resp.json()
            if "choices" not in resp_data:
                print(f"DEBUG: Erro da API LLM: {resp_data}")
                return
            content = resp_data['choices'][0]['message']['content']
        except Exception as e:
            print(f"Erro ao chamar LLM: {e}")
            return

        print(f"Pensamento da IA: {content}")
        messages.append({"role": "assistant", "content": content})

        # Tentar encontrar o JSON da ferramenta na resposta
        match = re.search(r'\{.*"tool":.*\}', content, re.DOTALL)
        if match:
            try:
                tool_call = json.loads(match.group(0))
                tool_name = tool_call.get("tool")
                
                # Normalização de nomes (caso a LLM erre levemente)
                if tool_name == "run_test": tool_name = "run_connectivity_test"
                
                args = tool_call.get("args", {})
                
                print(f">> Executing Ferramenta MCP: {tool_name} com args {args}")
                
                result = ""
                if tool_name == "run_connectivity_test":
                    result = run_connectivity_test(**args)
                    print(">> (Aguardando execução do teste... 3s)")
                    time.sleep(3)
                elif tool_name == "check_test_results":
                    result = check_test_results(**args)
                else:
                    result = f"Erro: Ferramenta {tool_name} não encontrada."
                
                print(f">> Resultado MCP: {result}")
                
                # Devolve o resultado para a LLM
                messages.append({
                    "role": "user", 
                    "content": f"Resultado da Ferramenta: {result}\nAgora forneça a resposta final ou o próximo passo."
                })
                continue # Volta para o início do loop
            except json.JSONDecodeError:
                print("Falha ao ler JSON da ferramenta.")
                break
        else:
            # Se não houve chamada de ferramenta, é a resposta final
            break

if __name__ == "__main__":
    chat_with_agent("Por favor, verifique a conexão do serviço SERV-99. Se não tiver testes recentes, rode um novo.")
