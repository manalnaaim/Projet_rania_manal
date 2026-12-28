"""Analyse statique simple d'une requête SQL."""
import sqlparse
from db_connector import DBConnector

class QueryAnalyzer:
    def __init__(self, db: DBConnector):
        self.db = db

    def analyze(self, query):
        parsed = sqlparse.parse(query)
        if not parsed:
            return {"query_type": "UNKNOWN", "tables": [], "issues": ["Requête vide."]}
        stmt = parsed[0]
        upper = query.upper()
        issues = []
        if "SELECT *" in upper:
            issues.append("SELECT * détecté : sélectionner uniquement les colonnes nécessaires.")
        if " WHERE " not in f" {upper} " and upper.lstrip().startswith("SELECT"):
            issues.append("Aucune clause WHERE : risque de lecture d'un grand nombre de lignes.")
        joins = upper.count(" JOIN ")
        if joins >= 3:
            issues.append(f"{joins} jointures : vérifier les index et le plan d'exécution.")
        if "ORDER BY" in upper and "WHERE" not in upper:
            issues.append("ORDER BY sans filtre : tri potentiellement coûteux.")
        return {
            "query": query,
            "query_type": stmt.get_type(),
            "tables": self._tables(upper),
            "has_where": "WHERE" in upper,
            "joins": joins,
            "has_order_by": "ORDER BY" in upper,
            "has_group_by": "GROUP BY" in upper,
            "has_wildcard": "SELECT *" in upper,
            "issues": issues
        }

    @staticmethod
    def _tables(upper):
        import re
        return re.findall(r'\b(?:FROM|JOIN)\s+["`]?([A-Za-z_]\w*)', upper)
