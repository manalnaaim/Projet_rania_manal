"""Produit un rapport de diagnostic lisible."""
class PerformanceExplainer:
    def explain(self, analysis, benchmark, index_suggestions):
        lines = [
            "=" * 58, "RAPPORT DE PERFORMANCE", "=" * 58,
            f"\n[1] Verdict : {benchmark['verdict']}",
            f"    Temps mesuré : {benchmark['elapsed_ms']} ms",
            "\n[2] Problèmes détectés :"
        ]
        lines.extend([f"    - {x}" for x in analysis.get("issues", [])]
                     or ["    - Aucun problème statique majeur."])
        lines.append("\n[3] Plan d'exécution :")
        lines.extend([f"    - {s.get('detail', s)}" for s in benchmark["plan"]])
        lines.append(f"\n[4] Scans complets : {len(benchmark['full_scans'])}")
        lines.append("\n[5] Index recommandés :")
        if index_suggestions:
            for s in index_suggestions:
                lines.append(f"    • {s['sql']}\n      Raison : {s['reason']}")
        else:
            lines.append("    - Aucun index supplémentaire suggéré.")
        lines.append("\nNote : les suggestions d'index doivent être testées sur une copie modifiable.")
        lines.append("=" * 58)
        return "\n".join(lines)
