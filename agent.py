"""Orchestre diagnostic, génération SQL, RAG et exécution."""
from db_connector import DBConnector
from query_analyzer import QueryAnalyzer
from slow_query_detector import SlowQueryDetector
from index_advisor import IndexAdvisor
from performance_explainer import PerformanceExplainer
from sql_generator import SQLGenerator
from llm_client import LLMClient
from rag_engine import RAGEngine
from safety import assert_safe
from config import SLOW_THRESHOLD_MS, MAX_ROWS

class DBAgent:
    def __init__(self, db_path, db_id, slow_threshold_ms=SLOW_THRESHOLD_MS):
        self.db = DBConnector(db_path)
        self.llm = LLMClient()
        self.rag = RAGEngine(self.llm)
        self.db_id = db_id
        self.analyzer = QueryAnalyzer(self.db)
        self.detector = SlowQueryDetector(self.db, slow_threshold_ms)
        self.advisor = IndexAdvisor(self.db)
        self.explainer = PerformanceExplainer()
        self.sql_gen = SQLGenerator(self.db, self.llm, self.rag, db_id)

    def index_database(self):
        schema = self.db.get_schema_summary()
        if not self.llm.is_available():
            return {"indexed": False, "chunks": 0,
                    "message": "Ollama indisponible : schéma chargé, indexation RAG ignorée."}
        try:
            count = self.rag.index_schema(self.db_id, schema)
            return {"indexed": True, "chunks": count, "message": "Schéma indexé dans Qdrant."}
        except Exception as exc:
            return {"indexed": False, "chunks": 0, "message": f"Indexation RAG impossible : {exc}"}

    def full_diagnostic(self, query):
        assert_safe(query)
        analysis = self.analyzer.analyze(query)
        benchmark = self.detector.benchmark(query)
        suggestions = self.advisor.recommend(query)
        report = self.explainer.explain(analysis, benchmark, suggestions)
        llm_note = None
        if self.llm.is_available():
            llm_note = self.llm.ask(
                f"Requête : {query}\nPlan : {benchmark['plan']}\n"
                f"Problèmes : {analysis['issues']}\n"
                "Explique en français les causes possibles et deux optimisations prioritaires.",
                system="Tu es un DBA senior. Sois concis, précis et prudent."
            )
        return {
            "analysis": analysis, "benchmark": benchmark,
            "index_suggestions": suggestions, "report": report,
            "llm_advice": llm_note
        }

    def nl2sql(self, question):
        return self.sql_gen.generate(question)

    def execute_query(self, query):
        assert_safe(query)
        columns, rows, elapsed, truncated = self.db.execute(query, max_rows=MAX_ROWS)
        return {
            "columns": columns,
            "rows": [[self._json_value(v) for v in row] for row in rows],
            "elapsed_ms": round(elapsed, 2),
            "truncated": truncated,
            "max_rows": MAX_ROWS
        }

    @staticmethod
    def _json_value(value):
        if isinstance(value, bytes):
            return value.hex()
        return value

    def close(self):
        try:
            self.db.close()
        finally:
            self.rag.close()
