"""Authentification simple par session pour l'interface locale."""
import os
import secrets
from dotenv import load_dotenv
from fastapi import Request, HTTPException

load_dotenv()

APP_USERNAME = os.getenv("DB_AGENT_USERNAME", "admin")
APP_PASSWORD = os.getenv("DB_AGENT_PASSWORD", "admin123")
SESSION_SECRET = os.getenv("DB_AGENT_SESSION_SECRET", "change-this-secret-before-deployment-2026")

def verify_credentials(username: str, password: str) -> bool:
    return secrets.compare_digest(username, APP_USERNAME) and secrets.compare_digest(password, APP_PASSWORD)

def require_login(request: Request):
    if not request.session.get("authenticated"):
        raise HTTPException(status_code=401, detail="Session expirée. Veuillez vous reconnecter.")
