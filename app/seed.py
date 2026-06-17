"""Seed / reset the database from the demo dataset (data/demo/*.csv).

Run directly:  python -m app.seed         (reset + load demo data)
The same importer powers /api/import, so this is just a convenience.
"""
from pathlib import Path
from sqlmodel import Session

from app.database import init_db, engine, DB_PATH
from app.importer import import_all_from_dir

DEMO_DIR = Path(__file__).resolve().parent.parent / "data" / "demo"


def seed(reset: bool = True):
    if reset and DB_PATH.exists():
        DB_PATH.unlink()
    init_db()
    with Session(engine) as session:
        results = import_all_from_dir(session, DEMO_DIR)
    return results


if __name__ == "__main__":
    print(f"Seeding database at {DB_PATH} from {DEMO_DIR} ...")
    for r in seed():
        line = f"  {r['entity']:<28} created={r['created']:<4} updated={r['updated']:<4}"
        if r["errors"]:
            line += f" errors={len(r['errors'])}"
        if r["warnings"]:
            line += f" warnings={len(r['warnings'])}"
        print(line)
        for e in r["errors"][:5]:
            print("      ERROR:", e)
    print("Done.")
