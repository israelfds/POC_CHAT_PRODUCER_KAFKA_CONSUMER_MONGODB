import subprocess
import json

def _executar_ferramenta_mcp(nome_ferramenta, args={}):
    """
    Executa uma ferramenta MCP genericamente.
    """
    if args:
        python_cmd = (
            f"import asyncio; "
            f"from src.mcp_server import {nome_ferramenta}; "
            f"print(asyncio.run({nome_ferramenta}(**{args})))"
        )
    else:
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
            lines = [l for l in output.split('\n') if not l.strip().startswith('>>>')]
            return "\n".join(lines) if lines else "Sem retorno"
        else:
            return f"Erro na execução MCP: {resultado.stderr}"
    except Exception as e:
        return f"Erro ao chamar Docker: {e}"

def discover_tools():
    """Busca o schema das ferramentas no servidor MCP."""
    print(">>> AGENTE: Descobrindo ferramentas disponíveis no servidor MCP...")
    raw_schema = _executar_ferramenta_mcp("list_tools_schema")
    try:
        if raw_schema.startswith("Erro"):
            print("Falha na descoberta de tools. Usando fallback?")
            return []
        
        start = raw_schema.find('[')
        if start != -1:
            raw_schema = raw_schema[start:]
            
        return json.loads(raw_schema)
    except Exception as e:
        print(f"Erro ao parsear schema de tools: {e}")
        return []
