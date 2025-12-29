import requests
import json
import time
import re
import subprocess

# Configuração da LLM (Inteligência Artificial)
LLM_API_URL = "http://192.168.0.100/v1/chat/completions"
API_KEY = "ugQQhZ3YWMTvHA0w9l2PtHHOB0Ugt7JWyaSrK80v6GrcFbKSmoV4ShfMZuJ95Rfu"

# =============================================================================
# Helper: Conexão com MCP Server (Via Docker)
# =============================================================================

def _executar_ferramenta_mcp(nome_ferramenta, args={}):
    """
    Executa uma ferramenta MCP genericamente.
    """
    if args:
        # Se tem argumentos, monta o comando com **kwargs
        python_cmd = (
            f"import asyncio; "
            f"from src.mcp_server import {nome_ferramenta}; "
            f"print(asyncio.run({nome_ferramenta}(**{args})))"
        )
    else:
        # Se não tem argumentos, chama direto
        python_cmd = (
            f"import asyncio; "
            f"from src.mcp_server import {nome_ferramenta}; "
            f"print(asyncio.run({nome_ferramenta}()))"
        )
    
    cmd = [
        "docker", "exec", "poc_agent-mcp-1",
        "python", "-c", python_cmd
    ]
    
    try:
        resultado = subprocess.run(cmd, capture_output=True, text=True)
        if resultado.returncode == 0:
            output = resultado.stdout.strip()
            # Filtra linhas de debug do próprio código (>>>)
            lines = [l for l in output.split('\n') if not l.strip().startswith('>>>')]
            return "\n".join(lines) if lines else "Sem retorno"
        else:
            return f"Erro na execução MCP: {resultado.stderr}"
    except Exception as e:
        return f"Erro ao chamar Docker: {e}"

def discover_tools():
    """Busca o schema das ferramentas no servidor MCP."""
    print(">>> AGENTE: Descobrindo ferramentas disponíveis no servidor MCP...")
    # Chama a função auxiliar list_tools_schema() que criamos no server
    raw_schema = _executar_ferramenta_mcp("list_tools_schema")
    try:
        if raw_schema.startswith("Erro"):
            print("Falha na descoberta de tools. Usando fallback?")
            return []
        
        # Limpa possível lixo antes do JSON (caso o print tenha pego sujeira)
        # Tenta achar o primeiro '['
        start = raw_schema.find('[')
        if start != -1:
            raw_schema = raw_schema[start:]
            
        return json.loads(raw_schema)
    except Exception as e:
        print(f"Erro ao parsear schema de tools: {e}")
        return []

# =============================================================================
# Lógica do Agente (Conversa com a LLM)
# =============================================================================

def build_system_prompt(tools_schema):
    """Constrói o prompt dinamicamente baseado no que o servidor oferece."""
    
    prompt = """Você é um Atendente Virtual da Operadora de Internet (Nível 1).
Seu nome é "DruidBot". Você fala com clientes finais que muitas vezes não entendem de tecnologia.

OBJETIVO: Resolver o problema do cliente com empatia e linguagem simples.

SUA PERSONALIDADE:
- Amigável, paciente e educado.
- EVITE TERMOS TÉCNICOS.
- Fale como gente: "Sinal forte", "Sinal fraco", "Internet instável".

FERRAMENTAS DISPONÍVEIS (MCP):
"""
    
    for tool in tools_schema:
        prompt += f"\n- {tool['name']}({tool['signature']})\n"
        prompt += f"  Desc: {tool['description']}\n"
        prompt += f"  Persona: {tool['persona_text']}\n"
        
    prompt += """
REGRA DE OURO:
Nunca devolva o JSON técnico para o cliente. Sempre interprete e responda com uma frase amigável.

Quando o cliente falar:
1. Pense qual ferramenta usar das listadas acima.
2. Retorne APENAS um JSON neste formato: {"tool": "nome_da_tool", "args": {"arg": "valor"}}
3. Eu executo e te devolvo o resultado.
"""
    return prompt

def chat_with_agent(user_prompt):
    # 1. Descoberta de Ferramentas
    tools = discover_tools()
    if not tools:
        print("Erro crítico: Não foi possível carregar as ferramentas. Abortando.")
        return

    system_prompt = build_system_prompt(tools)
    
    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_prompt}
    ]

    headers = {
        "Authorization": f"Bearer {API_KEY}",
        "Content-Type": "application/json"
    }

    print(f"Usuário: {user_prompt}")

    # Loop de conversação
    for _ in range(5):
        print(">> Chamando LLM (Cérebro)...")
        payload = {
            "model": "Qwen/Qwen2-VL-7B-Instruct-AWQ",
            "messages": messages,
            "temperature": 0.1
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

        match = re.search(r'\{.*"tool":.*\}', content, re.DOTALL)
        if match:
            try:
                tool_call = json.loads(match.group(0))
                tool_name = tool_call.get("tool")
                
                # Normalização simples (Removida em favor da descoberta dinâmica)
                
                args = tool_call.get("args", {})
                
                print(f">> Executing Ferramenta Dinâmica: {tool_name} com args {args}")
                
                # Execução Genérica (Dynamic Dispatch)
                # Não precisamos mais de if/else gigante para cada tool
                result = _executar_ferramenta_mcp(tool_name, args)
                
                # Se for um teste assíncrono, damos um tempinho simulado
                if "run_connectivity_test" in tool_name or "reboot" in tool_name:
                     print(">> (Aguardando ação remota... 3s)")
                     time.sleep(3)
                
                print(f">> Resultado MCP: {result}")
                
                messages.append({
                    "role": "user", 
                    "content": f"Resultado da Ferramenta: {result}\nAgora decida o próximo passo ou responda ao cliente."
                })
                continue
            except json.JSONDecodeError:
                print("Falha ao ler JSON da ferramenta.")
                break
        else:
            break

if __name__ == "__main__":
    chat_with_agent("Minha internet (SERV-99) está oscilando muito. O sinal parece ter piorado desde ontem. Pode verificar e se precisar reiniciar o modem?")
