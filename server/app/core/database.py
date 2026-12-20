import sqlite3

from .config import DATA


def open_database():
    db = sqlite3.connect(DATA / "history.db")
    db.row_factory = sqlite3.Row
    db.execute("""CREATE TABLE IF NOT EXISTS history(
        id INTEGER PRIMARY KEY, fingerprint TEXT, job_id TEXT, title TEXT,
        profile TEXT, provider TEXT, created INTEGER, result TEXT)""")
    db.execute("CREATE INDEX IF NOT EXISTS lookup ON history(fingerprint)")
    return db
