from http import HTTPMethod
from typing import Any, Optional, Dict, List
from magiclib import AsyncBaseClient, aclient_config, ClientLogData, ProductTree

# --- LOGGING CONFIG ---
async def default_log_processor(log_data: ClientLogData, extras: Dict[str, Any]):
    print(f"[MagicLib Log] {log_data} | Extras: {extras}")

aclient_config.setup(default_log_processor)

# --- CLIENT WRAPPERS ---

class ExternalServiceRequest(AsyncBaseClient):
    """
    Dynamic wrapper for making requests using magiclib's class-based pattern.
    """
    def __init__(self, url: str, method: str = HTTPMethod.GET, fallback_url: Optional[str] = None):
        self._target_url = url
        self._target_method = method
        super().__init__(fallback_url=fallback_url)

    def _url(self) -> str:
        return self._target_url

    def _method(self):
        return self._target_method

class ResourceClient:
    """
    Domain-specific client that uses the magiclib wrapper under the hood.
    """
    def __init__(self, base_url: str):
        self.base_url = base_url.rstrip('/')

    async def get_resource_status(self, resource_id: str) -> Dict[str, Any]:
        url = f"{self.base_url}/status/{resource_id}"
        client = ExternalServiceRequest(url=url, method=HTTPMethod.GET)
        response = await client.request_data()
        
        return self._safe_json(response)

    async def reboot_resource(self, resource_id: str) -> Dict[str, Any]:
        url = f"{self.base_url}/resource/{resource_id}/reboot"
        client = ExternalServiceRequest(url=url, method=HTTPMethod.POST, fallback_url=None)
        response = await client.request_data()
        
        return self._safe_json(response)

    def _safe_json(self, response):
        if hasattr(response, 'json'):
            if callable(response.json):
                return response.json()
            return response.json
        return {}
