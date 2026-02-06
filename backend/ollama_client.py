import os
from typing import Optional, List
import requests

_MAX_TOKENS = int(os.getenv("MAX_TOKENS", "2000"))

class OllamaClient:
    def __init__(self, base_url: str, model: str, temperature: float = 0.0, timeout: int = 120):
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.temperature = float(temperature)
        self.timeout = int(timeout)

    def generate(self, prompt: str, system: Optional[str] = None, temperature: Optional[float] = None, stream: bool = False) -> str:
        url = f"{self.base_url}/api/generate"
        temp = self.temperature if temperature is None else float(temperature)
        payload = {
            "model": self.model,
            "prompt": prompt,
            "stream": False,
            "options": {"temperature": temp, "num_predict": _MAX_TOKENS},
        }
        if system:
            payload["system"] = system
        r = requests.post(url, json=payload, timeout=self.timeout)
        r.raise_for_status()
        data = r.json()
        return data.get("response", "")

    def invoke(self, prompt: str, system: Optional[str] = None) -> str:
        return self.generate(prompt, system=system)

    def health_check(self) -> bool:
        url = f"{self.base_url}/api/tags"
        try:
            r = requests.get(url, timeout=self.timeout)
            return r.status_code == 200
        except requests.RequestException:
            return False

    def list_models(self) -> List[str]:
        url = f"{self.base_url}/api/tags"
        try:
            r = requests.get(url, timeout=self.timeout)
            r.raise_for_status()
            data = r.json()
            models = data.get("models", [])
            return [m.get("name") for m in models if isinstance(m, dict) and m.get("name")]
        except Exception:
            return []

_client: Optional[OllamaClient] = None


def get_ollama_client() -> OllamaClient:
    global _client
    if _client is not None:
        return _client
    base_url = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
    model = os.getenv("OLLAMA_MODEL", "llama3.1")
    temperature = float(os.getenv("LLM_TEMP", "0.0"))
    timeout = int(os.getenv("LLM_TIMEOUT", "120"))
    _client = OllamaClient(base_url=base_url, model=model, temperature=temperature, timeout=timeout)
    return _client
