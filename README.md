# DruidBot - POC AI Agent for Network Support

## Visão Geral
DruidBot é um agente de IA projetado para auxiliar no suporte técnico de rede. Ele é capaz de realizar diagnósticos, analisar históricos de sinal e executar reboots em equipamentos simulados através de um fluxo de reparo ponta-a-ponta.

## Tecnologias e Arquitetura
- **Infrastructure**: Docker Compose, Kafka (Mensageria), MongoDB (Persistência).
- **Core API**: FastAPI (Ingestão de dados e simulação).
- **Worker**: Python Consumer para processamento de testes assíncronos.
- **AI Agent**: Implementação modular (Prompts, Tools, Logic/Hardening) usando LLM (Qwen).
- **Chat UI**: Interface web (HTML/JS/Vanilla CSS) com suporte a Streaming de respostas.

## Requisitos
- Docker e Docker Compose.
- Python 3.10 ou superior.

## Como Rodar

### 1. Iniciar a Infraestrutura (Docker)
Este passo levanta o Banco de Dados, Kafka, API de Ingestão e o Processor de Testes.
```bash
docker compose up -d --build
```

### 2. Iniciar o Servidor de Chat (Frontend + AI Agent)
Este servidor orquestra a conversa entre o Usuário e a IA.
```bash
# Recomendado: use um ambiente virtual (venv)
# Instale as dependências:
pip install fastapi uvicorn requests aiohttp pydantic-settings

# Inicie o servidor:
python3 frontend/server.py
```

### 3. Acessar a Interface
Abra o navegador em:
**[http://localhost:8501](http://localhost:8501)**

## Fluxo de Simulação de Reparo (Tutorial)
Para testar a inteligência do agente, siga estes passos:
1. **Reporte o Problema**: Digite "Minha internet está ruim".
2. **Diagnóstico**: O robô pedirá um teste de conectividade e verá o sinal em **-32.0 dBm** (Simulando sinal fraco).
3. **Ação**: O robô sugerirá o reinício do modem.
4. **Reparo**: Ao executar o reboot, o simulador muda o estado global no MongoDB para "Corrigido".
5. **Verificação**: A IA testa novamente e detecta **-22.5 dBm** (Sinal excelente).
6. **Finalização**: O sistema interrompe o loop de ferramentas e confirma que está tudo certo.

## Estrutura do Projeto
- `/ingestion-api`: API Core para gestão de recursos e diagnósticos.
- `/test-processor`: Worker que simula a execução técnica dos testes.
- `/ai-agent/src`: O "cérebro" do robô, separado por responsabilidades.
- `/frontend`: Servidor web e arquivos estáticos da interface de chat.
- `/mcp-server`: Servidor de ferramentas que conecta a IA ao hardware simulado.
