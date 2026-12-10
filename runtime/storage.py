"""Open the small SQLite store and apply local migrations atomically."""
from contextlib import contextmanager
import os
from pathlib import Path
import sqlite3
import threading

from runtime.errors import BusinessError

BASE = Path(__file__).resolve().parents[1]
DOMAIN = BASE / "domain"

# Command loops (notably the 32-call latency check) open one transaction per
# command on the same worker thread. Reuse that thread's connection per database
# path so the per-call connect/close (and the WAL last-connection checkpoint)
# is paid once rather than on every request. Transaction boundaries below are
# unchanged: every command still gets an explicit BEGIN and commit/rollback.
_POOL = threading.local()


def _pool():
    connections = getattr(_POOL, "connections", None)
    if connections is None:
        connections = {}
        _POOL.connections = connections
    return connections


def _pool_key(path):
    return str(Path(path) if path is not None else location())


def location():
    return Path(os.environ.get("SERVICE_DATABASE", "./data/service.sqlite3"))


def statements(path):
    buffer = []
    for line in path.read_text(encoding="utf-8").splitlines(keepends=True):
        buffer.append(line)
        value = "".join(buffer)
        if sqlite3.complete_statement(value):
            yield value.strip()
            buffer.clear()
    if any(line.strip() and not line.lstrip().startswith("--") for line in buffer):
        raise RuntimeError(f"Incomplete SQL in {path.name}")


def initialize(conn):
    schema = DOMAIN / "schema.sql"
    migrations = sorted((DOMAIN / "migrations").glob("*.sql"))
    expected = [("schema:domain", schema),
                *((f"schema:{path.name}", path) for path in migrations)]
    known = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='service_metadata'"
    ).fetchone()
    # Every request opens a fresh connection; once the root schema and all
    # ordered migrations are recorded, skip the per-connection write
    # transaction and DDL replay so read-heavy command paths stay bounded.
    if known:
        applied = {row[0] for row in conn.execute("SELECT name FROM service_metadata")}
        if all(key in applied and path.is_file() for key, path in expected):
            return
    conn.execute("BEGIN IMMEDIATE")
    try:
        for sql in statements(BASE / "runtime" / "schema.sql"):
            conn.execute(sql)
        for key, path in expected:
            if not path.is_file() or conn.execute(
                "SELECT 1 FROM service_metadata WHERE name=?", (key,),
            ).fetchone():
                continue
            for sql in statements(path):
                conn.execute(sql)
            conn.execute("INSERT INTO service_metadata VALUES (?, 'applied')", (key,))
        conn.commit()
    except BaseException:
        conn.rollback()
        raise


def connect(path=None):
    path = Path(path) if path is not None else location()
    if str(path) != ":memory:":
        path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, timeout=8)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("PRAGMA busy_timeout=8000")
        conn.execute("PRAGMA foreign_keys=ON")
        conn.execute("PRAGMA journal_mode=WAL")
        # WAL keeps readers unblocked; NORMAL avoids an fsync per commit on
        # the small catalog stores used by the command path (WAL still rules
        # out database corruption on application crash).
        conn.execute("PRAGMA synchronous=NORMAL")
        conn.execute("PRAGMA temp_store=MEMORY")
        initialize(conn)
    except BaseException:
        conn.close()
        raise
    return conn


@contextmanager
def transaction(path=None, *, write=True):
    key = _pool_key(path)
    pool = _pool()
    conn = pool.get(key)
    if conn is None:
        conn = connect(path)
        pool[key] = conn
    try:
        conn.execute("BEGIN IMMEDIATE" if write else "BEGIN")
        yield conn
        conn.commit()
    except sqlite3.IntegrityError as error:
        conn.rollback()
        raise BusinessError("This record conflicts with persistent constraints", code="constraint") from error
    except BaseException:
        conn.rollback()
        raise
    # The pooled connection stays open for the next command on this thread;
    # its transaction has been committed or rolled back above.
