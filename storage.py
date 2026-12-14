"""
storage.py — one place that decides where the FINAL explorer data lives.

The switch is `database_root` in .env:
  database_root=local          read and write local JSON files only
  database_root=live / unset   read from PostgreSQL; writes go to the local file
                               AND the database (the local file stays a backup)

Only the explorer data is stored in the database:
  clusters_meta.json   -> <schema>.claim_cluster_meta      (top-level fields, incl. members)
                          <schema>.claim_cluster_clusters  (one row per cluster)
  reports/**.json      -> <schema>.claim_cluster_reports   (kind, period) — kind: index/monthly/weekly/daily

Everything else (clusters.json, caches, claims_index.json, experiment/) stays local.
Connection settings come from .env: DB_HOST, DB_PORT, DB_NAME, DB_USER, DB_PASSWORD, DB_SCHEMA.
Live mode needs psycopg2 (installed in ~/Desktop/CodeBase/.venv).
"""

from __future__ import annotations

import json
import os
import re
import threading

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_META = os.path.join(HERE, "clusters_meta.json")
REPORTS_DIR = os.path.join(HERE, "reports")
REPORT_KINDS = ("monthly", "weekly", "daily")

T_META, T_CLUSTERS, T_REPORTS = "claim_cluster_meta", "claim_cluster_clusters", "claim_cluster_reports"
_conn = None
_lock = threading.Lock()


# ── settings ──────────────────────────────────────────────────────────────

def _load_env(path: str = os.path.join(HERE, ".env")) -> None:
    """KEY=VALUE lines into os.environ (a non-empty env var wins); strips inline # comments."""
    if not os.path.exists(path):
        return
    with open(path, encoding="utf-8") as fh:
        for raw in fh:
            line = raw.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, _, val = line.partition("=")
            val = val.split(" #")[0].split("\t#")[0].strip()
            if val.startswith("#"):
                val = ""
            if len(val) >= 2 and val[0] == val[-1] and val[0] in "\"'":
                val = val[1:-1]
            if key.strip() and not os.environ.get(key.strip()):
                os.environ[key.strip()] = val


_load_env()


def mode() -> str:
    """'local' only when database_root=local; anything else (live, empty, unset) is 'live'."""
    return "local" if os.environ.get("database_root", "").strip().lower() == "local" else "live"


def is_live() -> bool:
    return mode() == "live"


def schema() -> str:
    s = os.environ.get("DB_SCHEMA", "public").strip() or "public"
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", s):
        raise ValueError(f"DB_SCHEMA {s!r} is not a plain identifier")
    return s


def describe() -> str:
    if not is_live():
        return "local files (database_root=local)"
    return f"PostgreSQL {os.environ.get('DB_NAME', '?')} schema {schema()} (database_root={os.environ.get('database_root') or 'unset'})"


# ── database ──────────────────────────────────────────────────────────────

def connect():
    """A shared connection (reconnects if it dropped)."""
    global _conn
    try:
        import psycopg2
    except ImportError as exc:
        raise RuntimeError("live mode needs psycopg2: run with ~/Desktop/CodeBase/.venv/bin/python "
                           "or set database_root=local in .env") from exc
    if _conn is None or _conn.closed:
        missing = [k for k in ("DB_HOST", "DB_NAME", "DB_USER", "DB_PASSWORD") if not os.environ.get(k)]
        if missing:
            raise RuntimeError(f"live mode needs {', '.join(missing)} in .env")
        _conn = psycopg2.connect(host=os.environ["DB_HOST"], port=os.environ.get("DB_PORT", "5432"),
                                 dbname=os.environ["DB_NAME"], user=os.environ["DB_USER"],
                                 password=os.environ["DB_PASSWORD"], connect_timeout=20,
                                 application_name="claim_cluster_tool")
    return _conn


def _q(text: str):
    """SQL with {s} = the quoted schema name."""
    from psycopg2 import sql
    return sql.SQL(text).format(s=sql.Identifier(schema()))


def create_tables() -> None:
    ddl = """
    CREATE TABLE IF NOT EXISTS {s}.claim_cluster_meta (
        key         TEXT PRIMARY KEY,
        data        JSONB       NOT NULL,
        updated_at  TIMESTAMPTZ NOT NULL DEFAULT now()
    );
    CREATE TABLE IF NOT EXISTS {s}.claim_cluster_clusters (
        cluster_id  TEXT PRIMARY KEY,
        position    INTEGER     NOT NULL,
        name        TEXT,
        tags        TEXT[]      NOT NULL DEFAULT '{{}}',
        claim_count INTEGER     NOT NULL,
        data        JSONB       NOT NULL,
        updated_at  TIMESTAMPTZ NOT NULL DEFAULT now()
    );
    CREATE INDEX IF NOT EXISTS claim_cluster_clusters_tags_idx ON {s}.claim_cluster_clusters USING GIN (tags);
    CREATE TABLE IF NOT EXISTS {s}.claim_cluster_reports (
        kind        TEXT        NOT NULL CHECK (kind IN ('index', 'monthly', 'weekly', 'daily')),
        period      TEXT        NOT NULL,
        data        JSONB       NOT NULL,
        updated_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
        PRIMARY KEY (kind, period)
    );
    """
    with _lock:
        conn = connect()
        with conn, conn.cursor() as cur:
            # CREATE SCHEMA needs database-level rights even with IF NOT EXISTS, so only when missing
            cur.execute("SELECT 1 FROM information_schema.schemata WHERE schema_name = %s", (schema(),))
            if cur.fetchone() is None:
                cur.execute(_q("CREATE SCHEMA {s}"))
            cur.execute(_q(ddl))


def _db_save_explorer(data: dict) -> None:
    from psycopg2.extras import Json, execute_values
    top = {k: v for k, v in data.items() if k != "clusters"}
    rows = [(c["id"], i, c.get("name"), list(c.get("tags") or []), len(c.get("claims") or c.get("member_keys") or []),
             Json(c)) for i, c in enumerate(data["clusters"])]
    with _lock:
        conn = connect()
        with conn, conn.cursor() as cur:     # one transaction: readers never see a half-written set
            cur.execute(_q("INSERT INTO {s}.claim_cluster_meta (key, data, updated_at) VALUES ('explorer', %s, now()) "
                           "ON CONFLICT (key) DO UPDATE SET data = EXCLUDED.data, updated_at = now()"), (Json(top),))
            cur.execute(_q("DELETE FROM {s}.claim_cluster_clusters"))
            execute_values(cur, _q("INSERT INTO {s}.claim_cluster_clusters "
                                   "(cluster_id, position, name, tags, claim_count, data) VALUES %s").as_string(cur), rows,
                           page_size=200)


def _db_load_explorer() -> dict | None:
    with _lock:
        conn = connect()
        with conn, conn.cursor() as cur:
            cur.execute(_q("SELECT data FROM {s}.claim_cluster_meta WHERE key = 'explorer'"))
            row = cur.fetchone()
            if row is None:
                return None
            cur.execute(_q("SELECT data FROM {s}.claim_cluster_clusters ORDER BY position"))
            clusters = [r[0] for r in cur.fetchall()]
    return {**row[0], "clusters": clusters}


def explorer_version() -> str | None:
    """Cheap change marker for the explorer data (lets the server cache it between requests)."""
    if not is_live():
        try:
            return str(os.path.getmtime(DEFAULT_META))
        except OSError:
            return None
    with _lock:
        conn = connect()
        with conn, conn.cursor() as cur:
            cur.execute(_q("SELECT max(updated_at)::text FROM {s}.claim_cluster_meta WHERE key = 'explorer'"))
            row = cur.fetchone()
    return row[0] if row else None


def _db_save_report(kind: str, period: str, data: dict) -> None:
    from psycopg2.extras import Json
    with _lock:
        conn = connect()
        with conn, conn.cursor() as cur:
            cur.execute(_q("INSERT INTO {s}.claim_cluster_reports (kind, period, data, updated_at) VALUES (%s, %s, %s, now()) "
                           "ON CONFLICT (kind, period) DO UPDATE SET data = EXCLUDED.data, updated_at = now()"),
                        (kind, period, Json(data)))


def _db_load_report(kind: str, period: str) -> dict | None:
    with _lock:
        conn = connect()
        with conn, conn.cursor() as cur:
            cur.execute(_q("SELECT data FROM {s}.claim_cluster_reports WHERE kind = %s AND period = %s"), (kind, period))
            row = cur.fetchone()
    return row[0] if row else None


# ── local files ───────────────────────────────────────────────────────────

def _write_json(path: str, obj: dict) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".tmp", "w", encoding="utf-8") as fh:
        json.dump(obj, fh, ensure_ascii=False, indent=1)
    os.replace(path + ".tmp", path)


def _read_json(path: str) -> dict | None:
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return None


def report_path(kind: str, period: str) -> str:
    if kind == "index":
        return os.path.join(REPORTS_DIR, "index.json")
    if kind not in REPORT_KINDS or not re.fullmatch(r"[0-9A-Za-z-]+", period):
        raise ValueError(f"bad report {kind}/{period}")
    return os.path.join(REPORTS_DIR, kind, f"{period}.json")


# ── public API (used by the pipeline scripts and review_server.py) ────────

def load_explorer(path: str = DEFAULT_META) -> dict | None:
    """Explorer data: from the database in live mode, else from `path`. A non-default
    path is always read locally (lets scripts and experiments point at their own file)."""
    if is_live() and os.path.abspath(path) == DEFAULT_META:
        return _db_load_explorer()
    return _read_json(path)


def save_explorer(data: dict, path: str = DEFAULT_META) -> None:
    """Always writes the local file; in live mode also replaces the database copy."""
    _write_json(path, data)
    if is_live() and os.path.abspath(path) == DEFAULT_META:
        _db_save_explorer(data)


def load_report(kind: str, period: str = "") -> dict | None:
    if is_live():
        return _db_load_report(kind, period)
    return _read_json(report_path(kind, period))


def prune_reports(kind: str, keep: set) -> int:
    """Live mode: delete database reports of `kind` whose period is not in `keep`
    (local files are pruned by the caller). Returns the number of rows deleted."""
    if not is_live() or kind not in REPORT_KINDS:
        return 0
    with _lock:
        conn = connect()
        with conn, conn.cursor() as cur:
            cur.execute(_q("DELETE FROM {s}.claim_cluster_reports WHERE kind = %s AND NOT (period = ANY(%s))"),
                        (kind, sorted(keep)))
            return cur.rowcount


def save_report(kind: str, period: str, data: dict) -> None:
    _write_json(report_path(kind, period), data)
    if is_live():
        _db_save_report(kind, period, data)
