# DB Agent RAG — Analyse et optimisation SQL

Application FastAPI + SQLite + Ollama + Qdrant :
- Connexion avec session et déconnexion.
- Barre de navigation vers import, base active, assistant et diagnostic.
- Import d'une base SQLite (.db/.sqlite/.sqlite3).
- Indexation du schéma dans Qdrant et recherche RAG.
- Questions en français, génération SQL, validation et exécution SELECT en lecture seule.
- Affichage des erreurs SQL et proposition de correction par Ollama ; la correction n'est exécutée qu'après clic de l'utilisateur.
- Diagnostic, plan d'exécution et recommandations d'index.

## Installation Windows / PowerShell

```powershell
py -3.10 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
```

Installer les modèles (le modèle de génération est volontairement léger pour les PC à 8 Go de RAM) :

```powershell
ollama pull qwen2.5:0.5b
ollama pull nomic-embed-text
```

Copier `.env.example` vers `.env`, puis personnaliser les identifiants. Charger les variables dans PowerShell avant le lancement, par exemple :

```powershell
$env:LLM_MODEL="qwen2.5:0.5b"
$env:DB_AGENT_USERNAME="admin"
$env:DB_AGENT_PASSWORD="VotreMotDePasseFort"
$env:DB_AGENT_SESSION_SECRET="UneCleAleatoireLongueEtUnique"
```

Démarrer Ollama dans un autre terminal si nécessaire (`ollama serve`), puis :

```powershell
uvicorn api:app --reload
```

Ouvrir http://127.0.0.1:8000. Identifiants par défaut si aucune variable n'est définie : `admin` / `admin123` (à changer avant tout usage exposé au réseau).

## Sécurité et limites

Les requêtes exécutables sont limitées à la lecture seule ; les résultats sont plafonnés à 500 lignes et les imports à 100 Mo. L'agent affiche une correction SQL suggérée et la vérifie, mais attend une action explicite avant exécution. L'authentification fournie convient à une démonstration locale ; pour un déploiement public, configurer HTTPS, secrets forts, protection CSRF/rate limiting et une gestion des utilisateurs persistante.
