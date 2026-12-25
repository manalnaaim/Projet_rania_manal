"""Mesure la durée d'une requête et lit son plan d'exécution."""
from safety import assert_safe

class SlowQueryDetector:
    def __init__(self, db, threshold_ms=50):
        self.db = db
        self.threshold_ms = threshold_ms

    def benchmark(self, query):
        assert_safe(query)
        _, _, elapsed, _ = self.db.execute(query, max_rows=500)
        plan = self.db.explain_query_plan(query.rstrip().rstrip(";"))
        full_scans = [
            step for step in plan
            if "SCAN" in str(step.get("detail", "")).upper()
            and "USING INDEX" not in str(step.get("detail", "")).upper()
        ]
        slow = elapsed >= self.threshold_ms
        if slow and full_scans:
            verdict = f"REQUÊTE LENTE ({elapsed:.2f} ms) avec {len(full_scans)} scan(s) complet(s)."
        elif slow:
            verdict = f"REQUÊTE LENTE ({elapsed:.2f} ms) : vérifier les jointures et le tri."
        elif full_scans:
            verdict = "Rapide sur ce volume, mais un scan complet est présent."
        else:
            verdict = "Performance correcte."
        return {
            "query": query, "elapsed_ms": round(elapsed, 2),
            "threshold_ms": self.threshold_ms, "is_slow": slow,
            "plan": plan, "full_scans": full_scans, "verdict": verdict
        }
