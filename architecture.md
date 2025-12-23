# Arquitetura do POC Agent

Este diagrama representa a estrutura atual do projeto após a refatoração para microsserviços.

```mermaid
graph TD
    %% Atores
    User([User / Operator])
    LLM_Local[("Local AI (Qwen)")]
    
    %% Componentes Client-Side
    subgraph ClientLayer [Client Layer]
        AgentScript["ai-agent/src/ai_agent.py (Python Client)"]
        MCP["mcp-server (Optional Integration)"]
    end
    
    %% Componentes Server-Side
    subgraph BackendServices [Backend Services Docker Compose]
        API["ingestion-api (FastAPI)"]
        Kafka{{"Kafka (Msg Broker)"}}
        Processor["test-processor (Worker)"]
        DB[("MongoDB (Compromise DB)")]
        Zookeeper[("Zookeeper")]
    end

    %% Fluxos
    User -->|Run Script| AgentScript
    AgentScript -->|1. Prompt NL| LLM_Local
    LLM_Local -->|2. Function Call| AgentScript
    
    AgentScript -->|3. POST /serviceDiagnostics| API
    MCP -->|POST /serviceDiagnostics| API
    
    API -->|4. Produce Event| Kafka
    Kafka -.->|Coord| Zookeeper
    
    Kafka -->|5. Consume Event| Processor
    Processor -->|6. Consult Inventory| API
    Processor -->|7. Persist Result (Test & Service)| DB
    
    %% Leitura de Resultados
    AgentScript -->|8. GET /serviceDiagnostics Result| API
    API -->|Query| DB
    
    %% Estilos
    style API fill:#e1f5fe,stroke:#01579b
    style Processor fill:#fff3e0,stroke:#e65100
    style Kafka fill:#212121,stroke:#000,color:#fff
    style DB fill:#e8f5e9,stroke:#1b5e20
```

## Fluxo de Dados

1.  **Ingestão**: O cliente (seja o script `ai_agent` ou outro sistema) envia um pedido de teste para a `ingestion-api`.
2.  **Enfileiramento**: A API valida o schema (TMF653) e publica a mensagem no tópico `service-test-requests` do **Kafka**. Retorna `200 OK` (Pending) imediatamente.
3.  **Processamento Assíncrono**: O `test-processor`, rodando em loop, consome a mensagem.
    *   Faz chamadas HTTP de volta à API para consultar dados do inventário (Mock TMF638/639).
    *   Simula a execução física.
4.  **Persistência**: O resultado normalizado é salvo no **MongoDB**.
5.  **Feedback**: O cliente faz polling (GET) na API para descobrir quando o status muda para `completed`.

## Diagrama de Sequência (Fluxo de Execução)

Este diagrama detalha a ordem das chamadas para um teste de conectividade.

```mermaid
sequenceDiagram
    participant User
    participant Agent as AI Agent (Client)
    participant LLM as Qwen/vLLM
    participant API as Ingestion API
    participant Kafka as Kafka (Topic)
    participant Worker as Test Processor
    participant Mongo as MongoDB

    %% 1. Solicitação da IA
    User->>Agent: "Verifique conexão do SERV-99"
    Agent->>LLM: Prompt (Tools + User msg)
    LLM-->>Agent: JSON {tool: "run_test", args: ...}
    
    %% 2. Ingestão (Fire and Forget)
    Agent->>API: POST /serviceDiagnostics (SERV-99)
    API->>API: Valida TMF653
    API->>Kafka: Produce (Event: pending)
    API-->>Agent: 201 Created (ID: 123)
    
    %% 3. Processamento Assíncrono
    Kafka->>Worker: Consume (Event: 123)
    Worker->>Worker: Normaliza Schema
    Worker->>API: GET /service/SERV-99 (Inventory)
    API-->>Worker: {resource: ONT-XYZ}
    Worker->>Worker: Executa Teste Físico (2s)
    Worker->>Mongo: Update Service Test {state: completed}
    Worker->>Mongo: Update Service Inventory {characteristic: result}
    
    %% 4. Polling e Resultado
    loop Polling
        Agent->>API: GET /serviceDiagnostics/123
        API->>Mongo: Query
        Mongo-->>API: {state: completed}
        API-->>Agent: JSON Result
    end
    
    Agent->>LLM: Tool Result (JSON)
    LLM-->>Agent: "Conexão verificada, sinal -22dBm"
    Agent-->>User: Resposta Final
```
