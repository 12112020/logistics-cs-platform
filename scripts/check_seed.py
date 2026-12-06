import sqlite3
from pathlib import Path

db = Path(__file__).resolve().parent.parent / "db" / "app.db"
conn = sqlite3.connect(db)
print("users:", conn.execute("SELECT username, role FROM users").fetchall())
print("articles:", conn.execute("SELECT id, title, source FROM knowledge_articles").fetchall())
print("tickets:", conn.execute("SELECT id, type, status FROM tickets").fetchall())