"""Database engine and session management.

Uses SQLite so the app runs with zero external services. The schema mirrors
the FormulaBase blueprint (Section 4); multi-valued attributes (claims, tags,
skin types, etc.) are stored as JSON arrays for MVP simplicity, while the
structural relationships (formula -> phase -> ingredient -> raw material,
raw material -> supplier, active profile -> raw material) use real foreign keys.
"""
from pathlib import Path
from sqlmodel import SQLModel, create_engine, Session

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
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
    cur = dbapi_conn.cursor()
    cur.execute("PRAGMA journal_mode=WAL")
    cur.execute("PRAGMA synchronous=NORMAL")
    cur.execute("PRAGMA temp_store=MEMORY")
    cur.execute("PRAGMA cache_size=-20000")  # ~20 MB page cache
    cur.close()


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
