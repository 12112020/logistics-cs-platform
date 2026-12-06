import sqlite3
from pathlib import Path

db = Path(__file__).resolve().parent.parent / "db" / "app.db"
conn = sqlite3.connect(db)
print(conn.execute(
    "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"
).fetchall())