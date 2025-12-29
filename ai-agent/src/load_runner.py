import asyncio
import aiohttp
import time

API_BASE_URL = "http://localhost:8000"

async def send_request(session, url, payload):
    try:
        # Add a 60 second timeout per request to tolerate high queuing
        async with session.post(url, json=payload, timeout=60) as response:
            return response.status
    except Exception as e:
        if isinstance(e, asyncio.TimeoutError):
            return "TIMEOUT"
        return f"ERR:{type(e).__name__}"

async def run_load_test(rate, duration):
    print(f">>> Iniciando Teste de Carga: {rate} reqs/s por {duration} segundos.")
    print(f">>> Alvo: {API_BASE_URL}/serviceDiagnostics")
    
    url = f"{API_BASE_URL}/serviceDiagnostics"
    payload = {
        "name": "Load Test",
        "mode": "ONDEMAND",
        "@type": "ConnectivityTest",
        "relatedService": {
            "id": "SERV-LOAD-TEST",
            "@referredType": "Service"
        },
        "characteristic": [
            {"name": "load_test", "value": "true", "@type": "StringCharacteristic"}
        ]
    }

    # Total timeout slightly larger than duration to allow cleanup
    timeout = aiohttp.ClientTimeout(total=duration + 10)
    async with aiohttp.ClientSession(timeout=timeout) as session:
        start_time = time.time()
        tasks = []
        
        while time.time() - start_time < duration:
            loop_start = time.time()
            
            # Fire batch of requests
            current_tasks = []
            for _ in range(rate):
                current_tasks.append(asyncio.create_task(send_request(session, url, payload)))
            
            tasks.extend(current_tasks)
            
            # Sleep remainder of the second to maintain rate
            elapsed = time.time() - loop_start
            if elapsed < 1.0:
                await asyncio.sleep(1.0 - elapsed)
            else:
                print(f"WARN: Can't keep up with rate {rate}/s")
            
            # Progress Log
            print(f"Enviadas: {len(tasks)} requisições...")

        print(">>> Aguardando respostas pendentes...")
        # Wait for all tasks to complete with a deadline
        results = await asyncio.gather(*tasks, return_exceptions=True)
        
        # Filter valid results and errors
        status_counts = {}
        for r in results:
            if isinstance(r, Exception):
                key = f"EXC:{type(r).__name__}"
            else:
                key = r
            
            status_counts[key] = status_counts.get(key, 0) + 1
            
        success = status_counts.get(200, 0)
        
        print(f"\n=== Relatório de Carga ===")
        print(f"Total Tentativas: {len(tasks)}")
        print(f"Sucesso (200 OK): {success}")
        print(f"Taxa Real: {len(tasks) / (time.time() - start_time):.2f} req/s")
        print("\nDetalhamento dos Resultados:")
        for status, count in status_counts.items():
            print(f" - {status}: {count}")
