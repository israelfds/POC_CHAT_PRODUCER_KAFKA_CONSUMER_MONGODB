from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
import sys
import os

# Add ai-agent/src to path to import ai_agent
# Assuming we run this from project root or frontend dir, we need to locate ai-agent
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '../ai-agent/src')))

try:
    from ai_agent import discover_tools, build_system_prompt, process_chat_message
except ImportError as e:
    print(f"Erro ao importar ai_agent: {e}")
    sys.exit(1)

app = FastAPI(title="DruidBot Chat Interface")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# Global conversation state
conversation_history = []

class ChatInput(BaseModel):
    message: str

from contextlib import asynccontextmanager

def initialize_conversation():
    """Reinicia o histórico com o System Prompt atualizado e Reseta a Simulação."""
    global conversation_history
    print(">>> Carregando ferramentas e prompt...")
    
    # --- Reset da Simulação (Sinal Ruim) ---
    try:
        import requests
        requests.post("http://localhost:8000/serviceDiagnostics/simulation/reset", timeout=2)
        print(">>> Simulação resetada para 'broken' via Ingestion API.")
    except Exception as e:
        print(f"AVISO: Falha ao resetar simulação (API offline?): {e}")
    # ---------------------------------------

    tools = discover_tools()
    if not tools:
        print("AVISO: Nenhuma ferramenta encontrada ou erro no MCP.")
        system_prompt = "Você é um assistente, mas suas ferramentas falharam. Avise o usuário."
    else:
        system_prompt = build_system_prompt(tools)
    
    conversation_history = [
        {"role": "system", "content": system_prompt}
    ]

@asynccontextmanager
async def lifespan(app: FastAPI):
    print(">>> Inicializando DruidBot Server...")
    initialize_conversation()
    print(">>> Pronto para receber mensagens.")
    yield
    print(">>> Desligando DruidBot Server...")

app = FastAPI(title="DruidBot Chat Interface", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

from fastapi.responses import StreamingResponse
import json

@app.post("/chat")
def chat_endpoint(input_data: ChatInput):
    global conversation_history
    
    user_msg = input_data.message
    print(f"Recebido do Frontend: {user_msg}")
    
    conversation_history.append({"role": "user", "content": user_msg})
    
    def event_stream():
        # Iterate over the generator from ai_agent
        for update in process_chat_message(conversation_history):
            # Serialize to JSON and add newline for simple stream parsing
            yield json.dumps(update) + "\n"

    return StreamingResponse(event_stream(), media_type="application/x-ndjson")

@app.post("/reset")
def reset_chat():
    initialize_conversation()
    return {"status": "Chat resetado"}

# Mount static files (Frontend HTML)
# Note: We mount at root to serve index.html by default
static_dir = os.path.join(os.path.dirname(__file__), "static")
app.mount("/", StaticFiles(directory=static_dir, html=True), name="static")

if __name__ == "__main__":
    import uvicorn
    # Rodar na porta 8501 como solicitado
    uvicorn.run(app, host="0.0.0.0", port=8501)
