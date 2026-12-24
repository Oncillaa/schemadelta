"""Bounded metadata snapshots from explicit, stable SQLite files."""

from __future__ import annotations

import hashlib
import json
import sqlite3
import stat
from contextlib import contextmanager, closing
from pathlib import Path

MAX_ROWS = 50_000
MAX_TEXT = 1024 * 1024
PRAGMA_NAMES = frozenset({"table_list", "table_xinfo", "index_list", "index_xinfo", "foreign_key_list"})
CATALOG_COLUMNS = frozenset({"type", "name", "tbl_name", "sql", "rootpage"})


class SchemaError(Exception):
    """Unable to safely compare the specified SQLite schemas."""


def fingerprint(text: str | None) -> str | None:
    return None if text is None else hashlib.sha256(text.encode("utf-8")).hexdigest()


def default_is_nullish(text: str | None) -> bool:
    """Identify an absent or literal NULL default without evaluating SQL.

    SQLite returns parenthesized expressions and comments as metadata text.
    Accept only whitespace, SQL comments, balanced wrapping parentheses and
    the literal NULL token. All other expressions require manual review.
    """
    if text is None:
        return True
    index = depth = 0
    saw_null = False
    while index < len(text):
        char = text[index]
        if char.isspace():
            index += 1
        elif text.startswith("/*", index):
            end = text.find("*/", index + 2)
            if end < 0:
                return False
            index = end + 2
        elif text.startswith("--", index):
            end = text.find("\n", index + 2)
            index = len(text) if end < 0 else end + 1
        elif char == "(" and not saw_null:
            depth += 1
            index += 1
        elif char == ")" and saw_null and depth:
            depth -= 1
            index += 1
        elif not saw_null and text[index:index + 4].upper() == "NULL":
            saw_null = True
            index += 4
        else:
            return False
    return saw_null and depth == 0


def stable_json(item: object) -> str:
    return json.dumps(item, ensure_ascii=True, sort_keys=True, separators=(",", ":"))


def _sidecars(path: Path) -> None:
    for suffix in ("-wal", "-shm", "-journal"):
        if Path(str(path) + suffix).is_symlink() or Path(str(path) + suffix).exists():
            raise SchemaError("SQLite sidecar present; use a closed, checkpointed offline snapshot instead")


def _identity(path: Path) -> tuple:
    info = path.stat()
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns


def _authorizer(action, arg1, arg2, database, source):
    if source is not None:
        return sqlite3.SQLITE_DENY
    if action == sqlite3.SQLITE_SELECT:
        return sqlite3.SQLITE_OK
    if (
        action == sqlite3.SQLITE_READ
        and database == "main"
        and arg1 in {"sqlite_master", "sqlite_schema"}
        and arg2 in CATALOG_COLUMNS
    ):
        return sqlite3.SQLITE_OK
    if action == sqlite3.SQLITE_PRAGMA and database == "main" and arg1 in PRAGMA_NAMES:
        return sqlite3.SQLITE_OK
    return sqlite3.SQLITE_DENY


@contextmanager
def _connection(path: Path):
    # Explicit filesystem path, never a caller-provided SQLite URI.
    if path.is_symlink() or not stat.S_ISREG(path.lstat().st_mode):
        raise SchemaError("expected an ordinary local database file, not a symlink")
    path = path.resolve(strict=True)
    uri = path.as_uri()
    if not uri.startswith("file:///"):
        raise SchemaError("network file URIs are unsupported")
    _sidecars(path)
    identity = _identity(path)
    with path.open("rb") as stream:
        if stream.read(16) != b"SQLite format 3\x00":
            raise SchemaError("not a supported SQLite version 3 database file")
    # immutable avoids WAL/shared-memory and journal side effects. Caller must
    # supply a stable, closed snapshot and not change it during the comparison.
    with closing(sqlite3.connect(uri + "?mode=ro&immutable=1", uri=True, timeout=1.0)) as conn:
        conn.execute("PRAGMA query_only=ON")
        conn.execute("PRAGMA trusted_schema=OFF")
        if conn.execute("PRAGMA trusted_schema").fetchone() != (0,):
            raise SchemaError("SQLite trusted_schema setting unavailable")
        if conn.execute("PRAGMA query_only").fetchone() != (1,):
            raise SchemaError("SQLite query_only setting unavailable")
        # Extension loading is disabled by default; explicitly disable if available.
        if hasattr(conn, "enable_load_extension"):
            conn.enable_load_extension(False)
        conn.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, MAX_TEXT)
        conn.set_authorizer(_authorizer)
        budget = 20_000
        def progress():
            nonlocal budget
            budget -= 1
            return int(budget <= 0)
        conn.set_progress_handler(progress, 1000)
        yield conn
    _sidecars(path)
    if _identity(path) != identity:
        raise SchemaError("database file changed during metadata collection")


class _Reader:
    def __init__(self, conn):
        self.conn = conn
        self.rows = 0
        self.text_bytes = 0

    def query(self, sql):
        for row in self.conn.execute(sql):
            self.rows += 1
            self.text_bytes += sum(len(value.encode("utf-8")) for value in row if isinstance(value, str))
            if self.rows > MAX_ROWS or self.text_bytes > 8 * MAX_TEXT:
                raise SchemaError("metadata collection limit exceeded")
            yield row

    def pragma(self, keyword, name=None):
        if keyword not in PRAGMA_NAMES:
            raise SchemaError("metadata operation not allowed")
        if name is None:
            return self.query("PRAGMA main." + keyword)
        if "\x00" in name:
            raise SchemaError("NUL in schema object name")
        quoted = '"' + name.replace('"', '""') + '"'
        return self.query(f"PRAGMA main.{keyword}({quoted})")


def _normalize_fields(value: dict) -> str:
    return stable_json(value)


def snapshot(path: Path) -> dict:
    if sqlite3.sqlite_version_info < (3, 37, 0):
        raise SchemaError("SQLite library 3.37 or newer is required")
    with _connection(path) as conn:
        reader = _Reader(conn)
        catalog = {}
        for kind, name, table, sql, rootpage in reader.query(
            "SELECT type, name, tbl_name, sql, rootpage FROM main.sqlite_schema"
        ):
            if name.lower().startswith("sqlite_"):
                continue
            if kind == "table" and not rootpage:
                # Reject before any virtual-table connection or introspection.
                raise SchemaError("virtual tables are unsupported")
            if kind not in {"table", "index", "view", "trigger"}:
                raise SchemaError("unknown schema object kind")
            catalog[(kind, name)] = {"table": table, "definition": fingerprint(sql)}
        tables = {}
        for expected_name in sorted(name for kind, name in catalog if kind == "table"):
            rows = list(reader.pragma("table_list", expected_name))
            if len(rows) != 1:
                raise SchemaError("inconsistent table metadata")
            db, name, kind, ncol, without_rowid, strict = rows[0]
            if (db, name, kind) != ("main", expected_name, "table"):
                raise SchemaError("unexpected table metadata")
            columns = {}
            for cid, col, declared_type, notnull, default, pk, hidden in reader.pragma("table_xinfo", name):
                columns[col] = {
                    "position": cid, "type": declared_type,
                    "not_null_flag": bool(notnull), "default": fingerprint(default),
                    "default_nullish": default_is_nullish(default),
                    "primary_key_order": pk, "kind": hidden,
                }
            if len(columns) != ncol:
                raise SchemaError("inconsistent table column metadata")
            indexes = {}
            automatic = []
            for _, index_name, unique, origin, partial in reader.pragma("index_list", name):
                keys = [
                    {"column": col, "descending": bool(desc), "collation": coll,
                     "kind": "expression" if cid == -2 else "rowid" if cid == -1 else "column"}
                    for _, cid, col, desc, coll, key in reader.pragma("index_xinfo", index_name) if key
                ]
                details = {"unique": bool(unique), "origin": origin, "partial": bool(partial), "keys": keys}
                if origin == "c":
                    details["definition"] = catalog[("index", index_name)]["definition"]
                    indexes[index_name] = details
                else:
                    # Autoindex names/ordinal numbers are not stable after a rebuild.
                    automatic.append(details)
            foreign = {}
            for fk, seq, target, local, remote, on_update, on_delete, match in reader.pragma(
                "foreign_key_list", name
            ):
                item = foreign.setdefault(fk, {
                    "target": target, "on_update": on_update, "on_delete": on_delete, "match": match,
                    "columns": [],
                })
                item["columns"].append((seq, local, remote))
            for item in foreign.values():
                item["columns"] = [
                    {"from": local, "to": remote} for _, local, remote in sorted(item["columns"])
                ]
            tables[name] = {
                "definition": catalog[("table", name)]["definition"],
                "strict": bool(strict), "without_rowid": bool(without_rowid),
                "columns": columns, "indexes": indexes,
                "autoindexes": sorted(automatic, key=_normalize_fields),
                "foreign_keys": sorted(foreign.values(), key=_normalize_fields),
            }
        expected = {name for kind, name in catalog if kind == "table"}
        if set(tables) != expected:
            raise SchemaError("inconsistent table catalog")
        return {
            "tables": tables,
            "views": {name: item for (kind, name), item in catalog.items() if kind == "view"},
            "triggers": {name: item for (kind, name), item in catalog.items() if kind == "trigger"},
        }
