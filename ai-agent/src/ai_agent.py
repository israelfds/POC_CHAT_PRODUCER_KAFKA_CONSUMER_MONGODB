import requests
import json
import time
import re
import argparse
import asyncio
import sys
import os
from dotenv import load_dotenv

# Carregar variáveis de ambiente do arquivo .env
load_dotenv()

# Importação dos Módulos Refatorados
from tools import discover_tools, _executar_ferramenta_mcp
from prompts import build_system_prompt
from logic import inject_service_id, analyze_result_for_hardening
from load_runner import run_load_test

# Configuração da LLM (Inteligência Artificial)
LLM_API_URL = os.getenv("LLM_API_URL")
API_KEY = os.getenv("API_KEY")

def process_chat_message(messages):
    """
    Processa um passo da conversa (Generator).
    Orquestra a interação entre LLM, Ferramentas e Lógica de Negócio.
    """
    headers = {
        "Authorization": f"Bearer {API_KEY}",
        "Content-Type": "application/json"
    }
    
    # Loop para resolução de ferramentas (max 15 iterações de pensamento)
    for _ in range(15):
        print(">> Chamando LLM (Cérebro)...")
        
        payload = {
            "model": "Qwen/Qwen2-VL-7B-Instruct-AWQ",
            "messages": messages,
            "temperature": 0.1,
            "max_tokens": 512
        }
        
        try:
            resp = requests.post(LLM_API_URL, headers=headers, json=payload)
            resp_data = resp.json()
            if "choices" not in resp_data:
                yield {"type": "error", "content": f"Erro da API LLM: {resp_data}"}
                return
            content = resp_data['choices'][0]['message']['content']
        except Exception as e:
            yield {"type": "error", "content": f"Erro ao chamar LLM: {e}"}
            return

        print(f"Pensamento da IA: {content}")
        # Adiciona resposta da IA ao histórico temporário
        messages.append({"role": "assistant", "content": content})

        match = re.search(r'\{.*"tool":.*\}', content, re.DOTALL)
        if match:
            try:
                tool_call = json.loads(match.group(0))
                tool_name = tool_call.get("tool")
                args = tool_call.get("args", {})
                
                # 1. Regra de Negócio: Injeção de ID
                args = inject_service_id(args, tool_name=tool_name)

                status_msg = f"Executando: {tool_name}..."
                if "check" in tool_name: status_msg = "Verificando conectividade..."
                if "history" in tool_name: status_msg = "Analisando histórico de sinal..."
                if "reboot" in tool_name: status_msg = "Reiniciando equipamento (pode demorar)..."
                
                print(f">> Executing Ferramenta Dinâmica: {tool_name}")
                yield {"type": "info", "content": status_msg}
                
                # 2. Execução da Ferramenta
                result = _executar_ferramenta_mcp(tool_name, args)
                
                if "check_connectivity" in tool_name or "reboot" in tool_name:
                     print(">> (Aguardando ação remota... 3s)")
                     time.sleep(3)

                # 3. Regra de Negócio: Hardening (Análise do Resultado)
                action, value = analyze_result_for_hardening(result)
                
                if action == 'stop':
                    yield {"type": "info", "content": f"Sinal excelente identificado ({value} dBm)."}
                    yield {"type": "response", "content": f"Verifiquei sua conexão e o sinal está excelente ({value} dBm). Está tudo certo com a chegada da internet em sua casa. Se ainda estiver sentindo lentidão, pode ser um problema no Wi-Fi ou no dispositivo específico."}
                    return
                elif action == 'append':
                    result += value # Adiciona a ordem do sistema ao resultado

                print(f">> Resultado MCP: {result}")
                
                # Devolve resultado para a IA
                messages.append({
                    "role": "user", 
                    "content": f"Resultado da Ferramenta: {result}\nAgora decida o próximo passo ou responda ao cliente."
                })
                continue
            except json.JSONDecodeError:
                yield {"type": "error", "content": "Falha ao ler JSON da ferramenta."}
                return
        else:
            # Se não pediu ferramenta, é a resposta final ao usuário
            yield {"type": "response", "content": content}
            return

    yield {"type": "error", "content": "Erro: Loop de ferramentas da IA excedeu o limite."}

def run_chat_mode(initial_prompt=None):
    if not initial_prompt:
        initial_prompt = "Minha internet (SERV-99) está oscilando muito. O sinal parece ter piorado desde ontem. Pode verificar e se precisar reiniciar o modem?"

    tools = discover_tools()
    if not tools:
        print("Erro crítico: Não foi possível carregar as ferramentas. Abortando.")
        return

    system_prompt = build_system_prompt(tools)
    
    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": initial_prompt}
    ]

    print(f"Usuário: {initial_prompt}")
    
    for update in process_chat_message(messages):
        print(f"Update: {update}")

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="AI Agent & Load Tester")
    parser.add_argument("--mode", choices=["chat", "load"], default="chat", help="Operation mode")
    parser.add_argument("--rate", type=int, default=100, help="Requests per second (for load mode)")
    parser.add_argument("--duration", type=int, default=10, help="Duration in seconds (for load mode)")
    
    args = parser.parse_args()
    
    if args.mode == "chat":
        run_chat_mode()
    elif args.mode == "load":
        asyncio.run(run_load_test(args.rate, args.duration))
