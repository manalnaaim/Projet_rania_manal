
"""Connexion SQLite en lecture seule et introspection du schéma."""

import sqlite3
import time
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class TableInfo:
    name: str
    columns: list[dict] = field(default_factory=list)
    indexes: list[dict] = field(default_factory=list)
    row_count: int = 0
    foreign_keys: list[dict] = field(default_factory=list)


class DBConnector:

    # Opérations interdites : modification de la base.
    DENIED_ACTIONS = {
        sqlite3.SQLITE_INSERT,
        sqlite3.SQLITE_UPDATE,
        sqlite3.SQLITE_DELETE,

        sqlite3.SQLITE_CREATE_INDEX,
        sqlite3.SQLITE_CREATE_TABLE,
        sqlite3.SQLITE_CREATE_TEMP_INDEX,
        sqlite3.SQLITE_CREATE_TEMP_TABLE,
        sqlite3.SQLITE_CREATE_TEMP_TRIGGER,
        sqlite3.SQLITE_CREATE_TEMP_VIEW,
        sqlite3.SQLITE_CREATE_TRIGGER,
        sqlite3.SQLITE_CREATE_VIEW,

        sqlite3.SQLITE_DROP_INDEX,
        sqlite3.SQLITE_DROP_TABLE,
        sqlite3.SQLITE_DROP_TEMP_INDEX,
        sqlite3.SQLITE_DROP_TEMP_TABLE,
        sqlite3.SQLITE_DROP_TEMP_TRIGGER,
        sqlite3.SQLITE_DROP_TEMP_VIEW,
        sqlite3.SQLITE_DROP_TRIGGER,
        sqlite3.SQLITE_DROP_VIEW,

        sqlite3.SQLITE_ALTER_TABLE,
        sqlite3.SQLITE_ATTACH,
        sqlite3.SQLITE_DETACH,
        sqlite3.SQLITE_REINDEX,
        sqlite3.SQLITE_ANALYZE,
    }

    # PRAGMA autorisés pour l'introspection.
    ALLOWED_PRAGMAS = {
        "table_info",
        "table_xinfo",
        "index_list",
        "index_info",
        "index_xinfo",
        "foreign_key_list",
        "database_list",
    }

    def __init__(self, db_path: str):

        path = Path(db_path).resolve()

        if not path.exists():
            raise FileNotFoundError(
                f"Base SQLite introuvable : {path}"
            )

        if not path.is_file():
            raise ValueError(
                f"Le chemin indiqué n'est pas un fichier : {path}"
            )

        self.db_path = str(path)

        # Connexion SQLite strictement en lecture seule.
        self.conn = sqlite3.connect(
            f"{path.as_uri()}?mode=ro",
            uri=True,
            check_same_thread=False,
            timeout=10
        )

        self.conn.row_factory = sqlite3.Row

        # Protection supplémentaire contre les écritures.
        self.conn.execute("PRAGMA query_only = ON")

        # Autorisation contrôlée des opérations SQLite.
        self.conn.set_authorizer(
            self._read_only_authorizer
        )

    @classmethod
    
    @classmethod
    def _read_only_authorizer(
        cls, action, arg1, arg2, db_name, trigger
    ):
        """Autorise les lectures et refuse les modifications."""

        denied = {
            sqlite3.SQLITE_INSERT,
            sqlite3.SQLITE_UPDATE,
            sqlite3.SQLITE_DELETE,
            sqlite3.SQLITE_CREATE_INDEX,
            sqlite3.SQLITE_CREATE_TABLE,
            sqlite3.SQLITE_CREATE_TEMP_INDEX,
            sqlite3.SQLITE_CREATE_TEMP_TABLE,
            sqlite3.SQLITE_CREATE_TEMP_TRIGGER,
            sqlite3.SQLITE_CREATE_TEMP_VIEW,
            sqlite3.SQLITE_CREATE_TRIGGER,
            sqlite3.SQLITE_CREATE_VIEW,
            sqlite3.SQLITE_DROP_INDEX,
            sqlite3.SQLITE_DROP_TABLE,
            sqlite3.SQLITE_DROP_TEMP_INDEX,
            sqlite3.SQLITE_DROP_TEMP_TABLE,
            sqlite3.SQLITE_DROP_TEMP_TRIGGER,
            sqlite3.SQLITE_DROP_TEMP_VIEW,
            sqlite3.SQLITE_DROP_TRIGGER,
            sqlite3.SQLITE_DROP_VIEW,
            sqlite3.SQLITE_ALTER_TABLE,
            sqlite3.SQLITE_ATTACH,
            sqlite3.SQLITE_DETACH,
            sqlite3.SQLITE_REINDEX,
            sqlite3.SQLITE_ANALYZE,
        }

        if action in denied:
            return sqlite3.SQLITE_DENY

        if action == sqlite3.SQLITE_PRAGMA:
            allowed_pragmas = {
                "table_info",
                "table_xinfo",
                "index_list",
                "index_info",
                "index_xinfo",
                "foreign_key_list",
                "database_list",
            }

            pragma_name = (arg1 or "").lower()

            # Ne pas refuser arg2 : il contient le nom
            # de la table ou de l'index concerné.
            if pragma_name not in allowed_pragmas:
                return sqlite3.SQLITE_DENY

        return sqlite3.SQLITE_OK


    def list_tables(self):

        rows = self.conn.execute("""
            SELECT name
            FROM sqlite_master
            WHERE type = 'table'
              AND name NOT LIKE 'sqlite_%'
            ORDER BY name
        """).fetchall()

        return [row["name"] for row in rows]

    def get_table_info(self, table: str) -> TableInfo:

        if table not in self.list_tables():
            raise ValueError(
                f"Table inconnue : {table}"
            )

        info = TableInfo(name=table)

        safe_table = table.replace('"', '""')

        # Informations sur les colonnes.
        rows = self.conn.execute(
            f'PRAGMA table_info("{safe_table}")'
        ).fetchall()

        for row in rows:
            info.columns.append({
                "name": row["name"],
                "type": row["type"],
                "notnull": bool(row["notnull"]),
                "pk": bool(row["pk"]),
                "default": row["dflt_value"],
            })

        # Informations sur les index.
        indexes = self.conn.execute(
            f'PRAGMA index_list("{safe_table}")'
        ).fetchall()

        for idx in indexes:

            index_name = idx["name"]
            safe_index = index_name.replace('"', '""')

            index_columns = self.conn.execute(
                f'PRAGMA index_info("{safe_index}")'
            ).fetchall()

            columns = [
                col["name"]
                for col in index_columns
            ]

            info.indexes.append({
                "name": index_name,
                "columns": columns,
                "unique": bool(idx["unique"]),
            })

        # Informations sur les clés étrangères.
        foreign_keys = self.conn.execute(
            f'PRAGMA foreign_key_list("{safe_table}")'
        ).fetchall()

        for fk in foreign_keys:
            info.foreign_keys.append({
                "table": fk["table"],
                "from": fk["from"],
                "to": fk["to"],
            })

        # Nombre de lignes.
        try:
            result = self.conn.execute(
                f'SELECT COUNT(*) FROM "{safe_table}"'
            ).fetchone()

            info.row_count = result[0]

        except sqlite3.Error:
            info.row_count = -1

        return info

    def get_schema_summary(self):

        parts = []

        for table in self.list_tables():

            info = self.get_table_info(table)

            columns = ", ".join(
                f'{col["name"]} {col["type"] or "TEXT"}'
                + (
                    " PRIMARY KEY"
                    if col["pk"]
                    else ""
                )
                for col in info.columns
            )

            parts.append(
                f"TABLE {table} "
                f"({info.row_count} lignes): {columns}"
            )

            for fk in info.foreign_keys:
                parts.append(
                    f'FOREIGN KEY {table}.{fk["from"]} '
                    f'-> {fk["table"]}.{fk["to"]}'
                )

            for idx in info.indexes:
                parts.append(
                    f'INDEX {idx["name"]} ON {table}'
                    f'({", ".join(idx["columns"])})'
                )

        return "\n".join(parts)

    def explain_query_plan(self, query):

        return [
            dict(row)
            for row in self.conn.execute(
                "EXPLAIN QUERY PLAN " + query
            ).fetchall()
        ]

    def execute(
        self,
        query,
        max_rows=500,
        timeout_seconds=8
    ):

        started = time.perf_counter()
        deadline = time.monotonic() + timeout_seconds

        self.conn.set_progress_handler(
            lambda: (
                1
                if time.monotonic() > deadline
                else 0
            ),
            10000
        )

        try:

            cursor = self.conn.execute(query)

            if cursor.description is None:
                raise PermissionError(
                    "Seules les requêtes qui retournent "
                    "des lignes sont autorisées."
                )

            columns = [
                description[0]
                for description in cursor.description
            ]

            rows = cursor.fetchmany(max_rows + 1)

            truncated = len(rows) > max_rows
            rows = rows[:max_rows]

            elapsed = (
                time.perf_counter() - started
            ) * 1000

            return (
                columns,
                [tuple(row) for row in rows],
                elapsed,
                truncated
            )

        finally:
            self.conn.set_progress_handler(None, 0)

    def close(self):

        if getattr(self, "conn", None) is not None:
            self.conn.close()
            self.conn = None
