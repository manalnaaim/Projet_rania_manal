import os
from dotenv import load_dotenv

load_dotenv()
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
UPLOAD_DIR = DATA_DIR / "uploads"
QDRANT_DIR = DATA_DIR / "qdrant"

for folder in (DATA_DIR, UPLOAD_DIR, QDRANT_DIR):
    folder.mkdir(parents=True, exist_ok=True)

LLM_PROVIDER = os.getenv("LLM_PROVIDER", "ollama").lower()
LLM_BASE_URL = os.getenv("LLM_BASE_URL", "http://127.0.0.1:11434").rstrip("/")
LLM_MODEL = os.getenv("LLM_MODEL", "qwen2.5:0.5b")
OLLAMA_EMBED_MODEL = os.getenv("OLLAMA_EMBED_MODEL", "nomic-embed-text")
MAX_UPLOAD_MB = int(os.getenv("DB_AGENT_MAX_UPLOAD_MB", "100"))
MAX_ROWS = int(os.getenv("DB_AGENT_MAX_ROWS", "500"))
SLOW_THRESHOLD_MS = float(os.getenv("DB_AGENT_SLOW_THRESHOLD_MS", "50"))
QDRANT_COLLECTION = "db_agent_knowledge"
