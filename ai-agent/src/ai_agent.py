import requests
import json
import time
import re

# Configuration
LLM_API_URL = "http://192.168.0.100/v1/chat/completions"
API_KEY = "ugQQhZ3YWMTvHA0w9l2PtHHOB0Ugt7JWyaSrK80v6GrcFbKSmoV4ShfMZuJ95Rfu"
POC_API_URL = "http://localhost:8000"

# --- Tools Implementation ---
def run_connectivity_test(service_id, priority="medium"):
    url = f"{POC_API_URL}/serviceDiagnostics"
    payload = {
        "name": f"Test triggered by AI for {service_id}",
        "mode": "ONDEMAND",
        "@type": "ConnectivityTest",
        "relatedService": {"id": service_id, "@referredType": "Service"},
        "characteristic": [{"name": "ai_request_priority", "value": priority, "@type": "StringCharacteristic"}]
    }
    try:
        resp = requests.post(url, json=payload)
        return json.dumps(resp.json())
    except Exception as e:
        return str(e)

def check_test_results(service_id):
    url = f"{POC_API_URL}/serviceDiagnostics"
    params = {"relatedService.id": service_id, "state": "completed"}
    try:
        resp = requests.get(url, params=params)
        data = resp.json()
        if not data: return "No completed tests found yet."
        latest = data[-1]
        return json.dumps({
            "test_id": latest.get("id"),
            "status": latest.get("state"),
            "measures": latest.get("testMeasure")
        })
    except Exception as e:
        return str(e)

# --- System Prompt with ReAct Instructions ---
SYSTEM_PROMPT = """You are a Network Diagnostics Assistant. 
You have access to the following tools:

1. run_connectivity_test(service_id: str, priority: str = "medium")
   - Use this to START a new test for a service.
   
2. check_test_results(service_id: str)
   - Use this to CHECK if a test is finished and get results.

When the user asks for help, follow this thought process:
1. Decide if you need to use a tool.
2. If yes, output ONLY a JSON object in this format:
   {"tool": "tool_name", "args": {"arg_name": "value"}}
3. Stop generating after the JSON.
4. I will paste the tool result back to you, then you can give the final answer.

Example:
User: Check SERV-01
You: {"tool": "check_test_results", "args": {"service_id": "SERV-01"}}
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

    print(f"User: {user_prompt}")

    # Maximum turns to prevent infinite loops
    for _ in range(3):
        print(">> Calling LLM...")
        payload = {
            "model": "Qwen/Qwen2-VL-7B-Instruct-AWQ",
            "messages": messages,
            "temperature": 0.1 # Low temp for deterministic JSON
        }
        
        try:
            resp = requests.post(LLM_API_URL, headers=headers, json=payload)
            resp_data = resp.json()
            if "choices" not in resp_data:
                print(f"DEBUG: Error from API: {resp_data}")
                return
            content = resp_data['choices'][0]['message']['content']
        except Exception as e:
            print(f"Error calling LLM: {e}")
            return

        print(f"AI Thought: {content}")
        messages.append({"role": "assistant", "content": content})

        # Try to find JSON in the response
        match = re.search(r'\{.*"tool":.*\}', content, re.DOTALL)
        if match:
            try:
                tool_call = json.loads(match.group(0))
                tool_name = tool_call.get("tool")
                args = tool_call.get("args", {})
                
                print(f">> Executing Tool: {tool_name} with {args}")
                
                result = ""
                if tool_name == "run_connectivity_test":
                    result = run_connectivity_test(**args)
                    print(">> (Simulating wait for test execution...)")
                    time.sleep(3)
                elif tool_name == "check_test_results":
                    result = check_test_results(**args)
                else:
                    result = f"Error: Tool {tool_name} not found."
                
                print(f">> Result: {result}")
                
                # Feedback to LLM
                messages.append({
                    "role": "user", 
                    "content": f"Tool Result: {result}\nNow provide the final answer or next step."
                })
                continue # Loop again to get final answer
            except json.JSONDecodeError:
                print("Failed to parse tool JSON.")
                break
        else:
            # No tool call detected, assume final answer
            break

if __name__ == "__main__":
    chat_with_agent("Por favor, verifique a conexão do serviço SERV-99. Se não tiver testes recentes, rode um novo.")
