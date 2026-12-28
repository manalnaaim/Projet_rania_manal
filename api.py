
import sqlite3
import uuid
from pathlib import Path
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request, UploadFile, File
from fastapi.responses import HTMLResponse, RedirectResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, Field
from starlette.middleware.sessions import SessionMiddleware

from auth import SESSION_SECRET, verify_credentials
from agent import DBAgent
from config import BASE_DIR, UPLOAD_DIR, MAX_UPLOAD_MB, SLOW_THRESHOLD_MS
from rag_engine import close_shared_qdrant


# ============================================================
# CONFIGURATION GLOBALE
# ============================================================

agents = {}
active_db_id = None


# ============================================================
# MODELES PYDANTIC
# ============================================================

class DiagnosticRequest(BaseModel):
    query: str = Field(min_length=1, max_length=10000)


class NL2SQLRequest(BaseModel):
    question: str = Field(min_length=2, max_length=2000)


class ExecuteRequest(BaseModel):
    sql: str = Field(min_length=1, max_length=10000)


class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=100)
    password: str = Field(min_length=1, max_length=200)


class FixSQLRequest(BaseModel):
    sql: str = Field(min_length=1, max_length=10000)
    error: str = Field(min_length=1, max_length=4000)


# ============================================================
# GESTION DES AGENTS
# ============================================================

def get_agent(db_id=None):
    selected_id = db_id or active_db_id

    if not selected_id or selected_id not in agents:
        raise HTTPException(
            status_code=400,
            detail="Aucune base de donnees n'est selectionnee."
        )

    return agents[selected_id]


def close_agent(agent):
    if agent is None:
        return

    try:
        if hasattr(agent, "close"):
            agent.close()
        elif hasattr(agent, "db") and hasattr(agent.db, "close"):
            agent.db.close()

    except Exception as exc:
        print(f"Erreur fermeture agent : {exc}")


# ============================================================
# VALIDATION SQLITE
# ============================================================

def inspect_sqlite(path):
    path = Path(path)

    if not path.exists() or not path.is_file():
        raise ValueError("Fichier SQLite introuvable.")

    with open(path, "rb") as file:
        header = file.read(16)

    if header != b"SQLite format 3\x00":
        raise ValueError(
            "Le fichier n'est pas une base SQLite valide."
        )

    connection = None

    try:
        connection = sqlite3.connect(
            f"{path.resolve().as_uri()}?mode=ro",
            uri=True,
            timeout=5
        )

        result = connection.execute(
            "PRAGMA quick_check"
        ).fetchone()

        if not result or result[0] != "ok":
            raise ValueError(
                "La base SQLite est endommagee."
            )

        tables = connection.execute("""
            SELECT name
            FROM sqlite_master
            WHERE type = 'table'
              AND name NOT LIKE 'sqlite_%'
            ORDER BY name
        """).fetchall()

        if not tables:
            raise ValueError(
                "La base ne contient aucune table utilisateur."
            )

        return [table[0] for table in tables]

    finally:
        if connection is not None:
            connection.close()


# ============================================================
# RECUPERATION DES INFORMATIONS DES TABLES
# ============================================================

def get_tables(agent):
    result = []

    for table_name in agent.db.list_tables():
        info = agent.db.get_table_info(table_name)

        result.append({
            "name": info.name,
            "columns": info.columns,
            "indexes": info.indexes,
            "foreign_keys": info.foreign_keys,
            "row_count": info.row_count
        })

    return result


# ============================================================
# INITIALISATION DE L'APPLICATION
# ============================================================

@asynccontextmanager
async def lifespan(app: FastAPI):
    global active_db_id

    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

    demo_path = BASE_DIR / "demo.db"

    if not demo_path.exists():
        connection = sqlite3.connect(demo_path)

        try:
            connection.executescript("""
                CREATE TABLE clients (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    nom TEXT NOT NULL,
                    email TEXT
                );

                CREATE TABLE commandes (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    client_id INTEGER,
                    montant REAL,
                    date_commande TEXT,
                    FOREIGN KEY (client_id) REFERENCES clients(id)
                );

                INSERT INTO clients (nom, email)
                VALUES
                    ('Ali', 'ali@example.com'),
                    ('Sara', 'sara@example.com'),
                    ('Youssef', 'youssef@example.com');

                INSERT INTO commandes (
                    client_id, montant, date_commande
                )
                VALUES
                    (1, 250.0, '2026-01-10'),
                    (2, 450.0, '2026-01-11'),
                    (1, 120.0, '2026-01-12');
            """)

            connection.commit()

        finally:
            connection.close()

    demo_id = "demo"

    demo_agent = DBAgent(
        str(demo_path),
        demo_id,
        SLOW_THRESHOLD_MS
    )

    agents[demo_id] = demo_agent
    active_db_id = demo_id

    print("Application DB Agent demarree.")

    try:
        yield

    finally:
        for agent in list(agents.values()):
            close_agent(agent)

        agents.clear()
        active_db_id = None

        close_shared_qdrant()

        print("Application DB Agent arretee.")


app = FastAPI(
    title="DB Agent - RAG & SQL",
    lifespan=lifespan
)


# ============================================================
# TEMPLATES ET FICHIERS STATIQUES
# ============================================================

templates = Jinja2Templates(
    directory=str(BASE_DIR / "templates")
)

app.mount(
    "/static",
    StaticFiles(directory=str(BASE_DIR / "static")),
    name="static"
)


# ============================================================
# AUTHENTIFICATION ET SESSIONS
# ============================================================

@app.middleware("http")
async def protect_application(request: Request, call_next):
    path = request.url.path

    public_paths = {
        "/login",
        "/api/login",
        "/health-public"
    }

    is_public = (
        path in public_paths
        or path.startswith("/static/")
    )

    if not is_public and not request.session.get("authenticated"):
        if path.startswith("/api/"):
            return JSONResponse(
                {"detail": "Veuillez vous connecter."},
                status_code=401
            )

        return RedirectResponse(
            url="/login",
            status_code=303
        )

    return await call_next(request)


app.add_middleware(
    SessionMiddleware,
    secret_key=SESSION_SECRET,
    same_site="lax",
    https_only=False,
    max_age=60 * 60 * 8
)


# ============================================================
# CONNEXION
# ============================================================

@app.get("/login", response_class=HTMLResponse)
async def login_page(request: Request):
    return templates.TemplateResponse(
        request=request,
        name="login.html",
        context={}
    )


@app.post("/api/login")
async def login(data: LoginRequest, request: Request):

    if not verify_credentials(data.username, data.password):
        raise HTTPException(
            status_code=401,
            detail="Identifiants incorrects."
        )

    request.session["authenticated"] = True
    request.session["username"] = data.username

    return {
        "success": True,
        "message": "Connexion reussie."
    }


@app.post("/api/logout")
async def logout(request: Request):
    request.session.clear()

    return {
        "success": True,
        "message": "Deconnexion reussie."
    }


# ============================================================
# PAGE PRINCIPALE
# ============================================================

@app.get("/", response_class=HTMLResponse)
async def home(request: Request):
    return templates.TemplateResponse(
        request=request,
        name="index.html",
        context={
            "username": request.session.get("username", "")
        }
    )


# ============================================================
# IMPORTATION D'UNE BASE SQLITE
# ============================================================

@app.post("/api/upload")
async def upload_database(file: UploadFile = File(...)):
    global active_db_id

    allowed_extensions = {
        ".db",
        ".sqlite",
        ".sqlite3"
    }

    filename = Path(file.filename or "").name
    extension = Path(filename).suffix.lower()

    if extension not in allowed_extensions:
        raise HTTPException(
            status_code=400,
            detail="Format non accepte. Utilisez .db, .sqlite ou .sqlite3."
        )

    destination = UPLOAD_DIR / (
        f"{uuid.uuid4().hex}{extension}"
    )

    new_agent = None
    transferred = False

    try:
        content = await file.read()

        if not content:
            raise HTTPException(
                status_code=400,
                detail="Le fichier envoye est vide."
            )

        if len(content) > MAX_UPLOAD_MB * 1024 * 1024:
            raise HTTPException(
                status_code=413,
                detail=f"Le fichier depasse la limite de {MAX_UPLOAD_MB} Mo."
            )

        with open(destination, "wb") as output:
            output.write(content)

        # Validation du fichier SQLite.
        detected_tables = inspect_sqlite(destination)

        # Creation de l'agent.
        db_id = uuid.uuid4().hex

        new_agent = DBAgent(
            str(destination),
            db_id,
            SLOW_THRESHOLD_MS
        )

        # Lecture des informations des tables.
        table_details = get_tables(new_agent)

        # Indexation du schema dans Qdrant.
        rag_result = new_agent.index_database()

        # Verification de la disponibilite d'Ollama.
        llm_available = new_agent.llm.is_available()

        # Sauvegarde des anciens agents.
        old_agents = list(agents.values())

        # Activation de la nouvelle base.
        agents.clear()
        agents[db_id] = new_agent
        active_db_id = db_id

        # Transfert de la responsabilite de fermeture.
        transferred = True
        new_agent = None

        # Fermeture des anciens agents.
        for old_agent in old_agents:
            close_agent(old_agent)

        print(
            f"Base importee : {filename} | "
            f"Tables : {len(detected_tables)} | "
            f"LLM : {llm_available}"
        )

        return {
            "success": True,
            "db_id": db_id,
            "filename": filename,
            "tables": detected_tables,
            "table_details": table_details,
            "rag": rag_result,
            "llm_available": llm_available,
            "message": "Base importee avec succes."
        }

    except HTTPException:
        if new_agent is not None:
            close_agent(new_agent)

        if not transferred and destination.exists():
            destination.unlink(missing_ok=True)

        raise

    except Exception as exc:
        print(
            f"ERREUR IMPORTATION SQLITE/RAG : "
            f"{type(exc).__name__}: {exc}"
        )

        if new_agent is not None:
            close_agent(new_agent)

        if not transferred and destination.exists():
            try:
                destination.unlink()
            except PermissionError:
                print("Le fichier importe est encore utilise.")

        raise HTTPException(
            status_code=500,
            detail=(
                f"Erreur lors de l'importation : "
                f"{type(exc).__name__}: {str(exc)}"
            )
        )

    finally:
        await file.close()


# ============================================================
# TABLES DE LA BASE ACTIVE
# ============================================================

@app.get("/api/tables")
async def list_tables():
    agent = get_agent()

    try:
        tables = get_tables(agent)

        return {
            "success": True,
            "db_id": active_db_id,
            "tables": tables,
            "total_tables": len(tables)
        }

    except Exception as exc:
        print(f"ERREUR LECTURE TABLES : {exc}")

        raise HTTPException(
            status_code=500,
            detail=f"Erreur de lecture des tables : {str(exc)}"
        )


# ============================================================
# HEALTH CHECK
# ============================================================

@app.get("/health-public")
async def health_public():
    return {
        "status": "ok"
    }


@app.get("/api/health")
async def health():
    agent = get_agent()

    try:
        llm_available = agent.llm.is_available()
    except Exception:
        llm_available = False

    return {
        "status": "ok",
        "active_db_id": active_db_id,
        "llm_available": llm_available
    }


# ============================================================
# DIAGNOSTIC SQL
# ============================================================

@app.post("/api/diagnostic")
async def diagnostic(data: DiagnosticRequest):
    agent = get_agent()

    try:
        report = agent.full_diagnostic(data.query)
        analysis = report.get("analysis", {})
        benchmark = report.get("benchmark", {})

        return {
            "success": True,
            "report": report.get("report"),
            "verdict": benchmark.get("verdict"),
            "elapsed_ms": benchmark.get("elapsed_ms"),
            "is_slow": benchmark.get("is_slow"),
            "plan": benchmark.get("plan"),
            "full_scans_count": len(benchmark.get("full_scans", [])),
            "issues": analysis.get("issues", []),
            "index_suggestions": report.get("index_suggestions", []),
            "llm_advice": report.get("llm_advice")
        }

    except PermissionError as exc:
        raise HTTPException(
            status_code=403,
            detail=str(exc)
        )

    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail=f"Erreur du diagnostic SQL : {str(exc)}"
        )


# ============================================================
# QUESTION EN LANGAGE NATUREL VERS SQL
# ============================================================

@app.post("/api/nl2sql")
async def nl2sql(data: NL2SQLRequest):
    agent = get_agent()

    try:
        return agent.nl2sql(data.question)

    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail=f"Erreur de generation SQL : {str(exc)}"
        )


# ============================================================
# EXECUTION SQL
# ============================================================

@app.post("/api/execute")
async def execute_sql(data: ExecuteRequest):
    agent = get_agent()

    try:
        return agent.execute_query(data.sql)

    except PermissionError as exc:
        raise HTTPException(
            status_code=403,
            detail=str(exc)
        )

    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail=f"Erreur d'execution SQL : {str(exc)}"
        )


# ============================================================
# CORRECTION AUTOMATIQUE SQL
# ============================================================

@app.post("/api/fix-sql")
async def fix_sql(data: FixSQLRequest):
    agent = get_agent()

    try:
        schema = agent.db.get_schema_summary()

        prompt = f"""
Tu es un expert SQLite.

Voici le schema de la base de donnees :
{schema}

Requete SQL incorrecte :
{data.sql}

Erreur obtenue :
{data.error}

Corrige la requete SQL.
Retourne uniquement la requete SQL corrigee,
sans explication et sans bloc Markdown.
"""

        if not getattr(agent, "llm", None):
            raise HTTPException(
                status_code=503,
                detail="Le modele LLM n'est pas disponible."
            )

        answer = agent.llm.ask(prompt)
        corrected_sql = agent.sql_gen._clean(answer)

        from safety import validate_read_query

        validate_read_query(corrected_sql)
        agent.db.explain_query_plan(corrected_sql)

        return {
            "success": True,
            "corrected_sql": corrected_sql,
            "message": "Requete SQL corrigee et validee."
        }

    except HTTPException:
        raise

    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail=f"Erreur de correction SQL : {str(exc)}"
        )


# ============================================================
# REINDEXATION RAG
# ============================================================

@app.post("/api/rag/reindex")
async def reindex_rag():
    agent = get_agent()

    try:
        result = agent.index_database()

        return {
            "success": True,
            "message": "Reindexation terminee.",
            "result": result
        }

    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail=f"Erreur pendant la reindexation RAG : {str(exc)}"
        )
