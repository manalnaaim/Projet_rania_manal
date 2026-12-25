"""Génère une requête SELECT à partir d'une question en français."""
import re
from safety import validate_read_query

class SQLGenerator:
    def __init__(self, db, llm, rag, db_id):
        self.db, self.llm, self.rag, self.db_id = db, llm, rag, db_id

    def generate(self, question):
        schema = self.db.get_schema_summary()
        context = []
        rag_used = False
        try:
            context = self.rag.search(self.db_id, question)
            rag_used = bool(context)
        except Exception as exc:
            print(f"[RAG] Recherche indisponible : {exc}")

        prompt = f"""
Schéma complet SQLite :
{schema}

Contexte RAG pertinent :
{chr(10).join(context) if context else "Aucun résultat RAG."}

Question utilisateur :
{question}

Règles impératives :
- Génère une seule requête SQLite en lecture seule (SELECT ou WITH ... SELECT).
- Utilise uniquement les tables et colonnes du schéma.
- Ne crée, ne modifie et ne supprime aucune donnée.
- Ne donne aucune explication, aucun Markdown, uniquement le SQL.
- Si la question demande un classement, ajoute un ORDER BY et un LIMIT pertinent.
- Si la question demande un nombre, utilise COUNT.
"""
        sql = self.llm.ask(
            prompt,
            system="Tu es un ingénieur DBA expert SQLite et Text-to-SQL. Réponds uniquement avec une requête SQL."
        )
        if sql:
            sql = self._clean(sql)
        else:
            sql = self._fallback(question)

        valid, error = validate_read_query(sql)
        if valid:
            try:
                self.db.explain_query_plan(sql.rstrip(";"))
            except Exception as exc:
                valid, error = False, str(exc)
        return {
            "question": question, "sql": sql, "valid": valid,
            "error": error, "rag_used": rag_used,
            "rag_context": context
        }

    @staticmethod
    def _clean(text):
        text = re.sub(r"```(?:sql)?", "", text, flags=re.I).replace("```", "")
        text = text.strip()
        # Ne conserve que la première instruction.
        return text.split(";")[0].strip() + ";"

    def _fallback(self, question):
        """Fallback prudent : ne prétend pas comprendre toute question."""
        q = question.lower()
        tables = self.db.list_tables()
        if not tables:
            return "SELECT 1;"
        # Repère un nom de table cité dans la question.
        target = next((t for t in tables if t.lower() in q), None)
        if not target:
            target = tables[0]
        info = self.db.get_table_info(target)
        columns = [c["name"] for c in info.columns]
        if any(x in q for x in ("combien", "nombre de", "count", "total")):
            return f'SELECT COUNT(*) AS total FROM "{target}";'
        limit_match = re.search(r'\b(\d+)\b', q)
        limit = int(limit_match.group(1)) if limit_match else 20
        limit = min(max(limit, 1), 100)
        return f'SELECT * FROM "{target}" LIMIT {limit};'
