from mcp.server.fastmcp import FastMCP
import httpx
import asyncio

# Create the MCP server instance
mcp = FastMCP("POC Agent")

API_URL = "http://localhost:8000"

@mcp.tool()
async def check_connectivity(service_id: str, priority: str = "medium") -> str:
    """
    Run a connectivity test for a specific service ID.
    
    Args:
        service_id: The ID of the service to test (e.g., "SERV-99").
        priority: The priority of the request (low, medium, high).
    """
    url = f"{API_URL}/serviceDiagnostics"
    payload = {
        "name": f"Test triggered via MCP for {service_id}",
        "mode": "ONDEMAND",
        "@type": "ConnectivityTest",
        "relatedService": {
            "id": service_id,
            "@referredType": "Service"
        },
        "characteristic": [
            {
                "name": "ai_request_priority",
                "value": priority,
                "@type": "StringCharacteristic"
            }
        ]
    }
    
    async with httpx.AsyncClient() as client:
        try:
            resp = await client.post(url, json=payload)
            if resp.status_code == 200:
                data = resp.json()
                return f"Test initiated successfully. Test ID: {data.get('id')}. Status: {data.get('state')}"
            else:
                return f"Failed to start test. Error: {resp.text}"
        except Exception as e:
            return f"Connection error: {e}"

@mcp.tool()
async def get_test_results(service_id: str) -> str:
    """
    Retrieve completed test results for a service.
    
    Args:
        service_id: The ID of the service to check.
    """
    url = f"{API_URL}/serviceDiagnostics"
    params = {
        "relatedService.id": service_id,
        "state": "completed"
    }
    
    async with httpx.AsyncClient() as client:
        try:
            resp = await client.get(url, params=params)
            if resp.status_code == 200:
                data = resp.json()
                if not data:
                    return f"No completed tests found for Service {service_id}."
                
                # Format the latest result
                latest = data[-1]
                measures = latest.get("testMeasure", [])
                measure_str = ", ".join([f"{m['metricName']}: {m['value']['value']} {m['unitOfMeasure']}" for m in measures])
                
                return f"Test Check Completed. \nID: {latest['id']}\nTime: {latest.get('endDateTime')}\nResult: {measure_str}"
            else:
                return f"Error fetching results: {resp.text}"
        except Exception as e:
            return f"Connection error: {e}"

@mcp.tool()
async def get_service_details(service_id: str) -> str:
    """
    Get technical details about a service.
    
    Args:
        service_id: The ID of the service (e.g., "SERV-99").
    """
    async with httpx.AsyncClient() as client:
        try:
            resp = await client.get(f"{API_URL}/service/{service_id}")
            if resp.status_code == 200:
                return str(resp.json())
            else:
                return f"Service not found: {resp.text}"
        except Exception as e:
            return f"Connection error: {e}"

if __name__ == "__main__":
    mcp.run()
