"""Suggestions d'index heuristiques (à valider avant création)."""
import re

class IndexAdvisor:
    def __init__(self, db):
        self.db = db

    def recommend(self, query):
        suggestions = []
        tables = re.findall(r'\b(?:FROM|JOIN)\s+["`]?(\w+)', query, re.I)
        where_cols = re.findall(r'\b(\w+)\s*(?:=|>|<|>=|<=|LIKE|IN)\s*', query, re.I)
        join_pairs = re.findall(r'\bON\s+\w+\.(\w+)\s*=\s*\w+\.(\w+)', query, re.I)
        order_cols = re.findall(r'\bORDER\s+BY\s+(?:\w+\.)?(\w+)', query, re.I)
        join_cols = [c for pair in join_pairs for c in pair]
        for table in dict.fromkeys(tables):
            try:
                info = self.db.get_table_info(table)
            except ValueError:
                continue
            existing = {tuple(i["columns"]) for i in info.indexes}
            candidates = set(c.lower() for c in where_cols + join_cols + order_cols)
            valid_cols = {c["name"].lower() for c in info.columns}
            for col in sorted(candidates & valid_cols):
                if (col,) in existing:
                    continue
                reason = (
                    f"Colonne {col} utilisée dans une jointure ou un filtre/tri."
                )
                suggestions.append({
                    "table": table, "columns": [col],
                    "sql": f'CREATE INDEX idx_{table}_{col} ON "{table}"("{col}");',
                    "reason": reason
                })
        return suggestions
