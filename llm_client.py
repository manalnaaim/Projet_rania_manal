"""Client Ollama local : génération SQL et embeddings."""
import requests
from config import LLM_PROVIDER, LLM_BASE_URL, LLM_MODEL, OLLAMA_EMBED_MODEL

class LLMClient:
    def __init__(self):
        self.provider = LLM_PROVIDER
        self.base_url = LLM_BASE_URL
        self.model = LLM_MODEL
        self.embedding_model = OLLAMA_EMBED_MODEL

    def is_available(self):
        if self.provider != "ollama":
            return False
        try:
            r = requests.get(f"{self.base_url}/api/tags", timeout=3)
            return r.ok
        except requests.RequestException:
            return False

    def ask(self, prompt, system=""):
        if self.provider != "ollama":
            return None
        try:
            r = requests.post(
                f"{self.base_url}/api/generate",
                json={
                    "model": self.model,
                    "system": system,
                    "prompt": prompt,
                    "stream": False,
                    "options": {"temperature": 0.1}
                },
                timeout=180
            )
            r.raise_for_status()
            return r.json().get("response", "").strip() or None
        except requests.RequestException as exc:
            print(f"[Ollama] Génération impossible : {exc}")
            return None

    def embed(self, texts):
        """Utilise /api/embed (versions Ollama récentes)."""
        if isinstance(texts, str):
            texts = [texts]
        r = requests.post(
            f"{self.base_url}/api/embed",
            json={"model": self.embedding_model, "input": texts},
            timeout=120
        )
        r.raise_for_status()
        vectors = r.json().get("embeddings", [])
        if not vectors or len(vectors) != len(texts):
            raise RuntimeError("Ollama n'a pas retourné tous les embeddings.")
        return vectors
