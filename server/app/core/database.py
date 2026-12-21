import sqlite3

from .config import DATA


def open_database():
    db = sqlite3.connect(DATA / "history.db")
    db.row_factory = sqlite3.Row
    db.execute("""CREATE TABLE IF NOT EXISTS history(
        id INTEGER PRIMARY KEY, fingerprint TEXT, job_id TEXT, title TEXT,
        profile TEXT, provider TEXT, created INTEGER, result TEXT)""")
    db.execute("CREATE INDEX IF NOT EXISTS lookup ON history(fingerprint)")
    columns = {row[1] for row in db.execute("PRAGMA table_info(history)")}
    for name in ("model_id", "model", "reasoning_effort", "provider_id"):
        if name not in columns:
            db.execute(f"ALTER TABLE history ADD COLUMN {name} TEXT")
    db.commit()
    return db
