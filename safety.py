"""Validation stricte : une seule requête SELECT/WITH, base en lecture seule."""
import sqlparse

def validate_read_query(query: str):
    if not isinstance(query, str) or not query.strip():
        return False, "La requête est vide."
    statements = [s for s in sqlparse.parse(query) if str(s).strip()]
    if len(statements) != 1:
        return False, "Une seule requête SQL est autorisée."
    normalized = statements[0].value.strip().rstrip(";").lstrip()
    first = normalized.split(None, 1)[0].upper() if normalized else ""
    if first not in {"SELECT", "WITH", "EXPLAIN"}:
        return False, "Seules les requêtes SELECT, WITH et EXPLAIN sont autorisées."
    # Les mots-clés d'écriture sont refusés même s'ils apparaissent après WITH.
    tokens = sqlparse.format(normalized, strip_comments=True).upper()
    forbidden = (
        " INSERT ", " UPDATE ", " DELETE ", " REPLACE ", " DROP ",
        " ALTER ", " CREATE ", " ATTACH ", " DETACH ", " VACUUM "
    )
    padded = " " + " ".join(tokens.split()) + " "
    if any(word in padded for word in forbidden):
        return False, "Une instruction de modification ou de suppression a été détectée."
    if first == "EXPLAIN" and not normalized.upper().startswith("EXPLAIN QUERY PLAN SELECT"):
        return False, "Seul EXPLAIN QUERY PLAN SELECT est autorisé."
    return True, "OK"

def assert_safe(query):
    ok, reason = validate_read_query(query)
    if not ok:
        raise PermissionError("Requête refusée : " + reason)
