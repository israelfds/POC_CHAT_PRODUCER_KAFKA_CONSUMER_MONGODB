import re

def inject_service_id(args, tool_name=None):
    """Fallback de segurança: Injeta service_id se a IA esquecer."""
    # Não injetar em ferramentas que não usam service_id
    if tool_name == "wait":
        return args

    if "service_id" not in args:
        print(">> AVISO: Injetando service_id='SERV-99' automaticamente.")
        args["service_id"] = "SERV-99"
    return args

def analyze_result_for_hardening(result):
    """
    Lógica de Hardening (Interpretação Forçada).
    Procura por menção de dBm e decide se corta a conversa ou dá ordens à IA.
    Retorna:
      - (None, None): Se não houve hardening relevante.
      - ('stop', signal_val): Se deve parar a conversa (sucesso).
      - ('append', message): Se deve adicionar avisos ao prompt.
    """
    if "dBm" in result:
        try:
            # Find all signal values (e.g. -22.5, -27, -30.0)
            matches = re.findall(r"(-?\d+(?:\.\d+)?)\s*dBm", result)
            if matches:
                 # Pega o primeiro valor encontrado
                signal_val = float(matches[0])
                
                if signal_val > -27.0:
                    # SHORT-CIRCUIT: Sinal bom
                    print(f">> HARD STOP: Sinal bom detectado ({signal_val}). Finalizando via código.")
                    return 'stop', signal_val
                else:
                    # Append Order
                    msg = f"\n\n[SISTEMA ORDENS: O sinal detectado ({signal_val} dBm) é FRACO (Pior que -27). Se ainda não reiniciou, REINICIE 1 VEZ.]"
                    return 'append', msg
        except Exception as e:
            print(f"Erro ao analisar sinal: {e}")
    
    return None, None
