"""Database engine and session management.

Uses SQLite so the app runs with zero external services. The schema mirrors
the FormulaBase blueprint (Section 4); multi-valued attributes (claims, tags,
skin types, etc.) are stored as JSON arrays for MVP simplicity, while the
structural relationships (formula -> phase -> ingredient -> raw material,
raw material -> supplier, active profile -> raw material) use real foreign keys.
"""
import os
from pathlib import Path
from sqlmodel import SQLModel, create_engine, Session

# Where the SQLite database lives.
#   - Local: the bundled ./data folder.
#   - Render (or any host with a disk): set FORMULABASE_DATA_DIR to the disk mount
#     (e.g. /var/data) so the database persists across restarts and redeploys.
#   - Vercel / AWS Lambda: the project filesystem is read-only and only /tmp is
#     writable, so we fall back there automatically. NOTE: /tmp is per-instance and
#     wiped on cold starts, so data does NOT persist between sessions on Vercel —
#     it's fine for a demo, but use Render with a disk for a real, persistent app.
def _resolve_data_dir() -> Path:
    explicit = os.environ.get("FORMULABASE_DATA_DIR")
    if explicit:
        return Path(explicit)
    if os.environ.get("VERCEL") or os.environ.get("AWS_LAMBDA_FUNCTION_NAME"):
        return Path("/tmp/formulabase")
    return Path(__file__).resolve().parent.parent / "data"

DATA_DIR = _resolve_data_dir()
try:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
except OSError:
    # last-ditch: read-only filesystem with no writable fallback
    pass
DB_PATH = DATA_DIR / "formulabase.db"

# check_same_thread=False so the dev server's threads can share the connection.
engine = create_engine(
    f"sqlite:///{DB_PATH}",
    echo=False,
    connect_args={"check_same_thread": False},
)

# Pragmas applied per-connection: WAL avoids writer-blocks-readers stalls and is
# much faster on Windows; NORMAL sync + memory temp store cut fsync overhead.
from sqlalchemy import event  # noqa: E402

@event.listens_for(engine, "connect")
def _sqlite_pragmas(dbapi_conn, _):
    try:
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA journal_mode=WAL")
        cur.execute("PRAGMA synchronous=NORMAL")
        cur.execute("PRAGMA temp_store=MEMORY")
        cur.execute("PRAGMA cache_size=-20000")  # ~20 MB page cache
        cur.close()
    except Exception:
        # Some hosted/networked filesystems reject WAL; the app still works in the
        # default rollback-journal mode, just a little slower.
        pass


def init_db() -> None:
    """Create all tables if they do not yet exist, then apply light migrations."""
    # Import models so they are registered on SQLModel.metadata before create_all.
    from app import models  # noqa: F401
    SQLModel.metadata.create_all(engine)
    _migrate()


def _migrate() -> None:
    """Add columns introduced after a database was first created.

    SQLAlchemy's create_all only creates missing *tables*, not missing *columns*,
    so when the schema grows we add the new columns here (SQLite ADD COLUMN).
    New databases already have them and skip this.
    """
    from sqlalchemy import inspect, text
    insp = inspect(engine)
    if "formula" not in insp.get_table_names():
        return
    cols = {c["name"] for c in insp.get_columns("formula")}
    additions = []
    if "is_design" not in cols:
        additions.append("ALTER TABLE formula ADD COLUMN is_design BOOLEAN DEFAULT 0")
    if "project_id" not in cols:
        additions.append("ALTER TABLE formula ADD COLUMN project_id INTEGER")
    if "category" not in cols:
        additions.append("ALTER TABLE formula ADD COLUMN category VARCHAR")
    if "spf_target" not in cols:
        additions.append("ALTER TABLE formula ADD COLUMN spf_target FLOAT")
    if additions:
        with engine.begin() as conn:
            for stmt in additions:
                conn.execute(text(stmt))


def get_session():
    """FastAPI dependency that yields a session per request."""
    with Session(engine) as session:
        yield session
