from pathlib import Path
import sqlite3

ROOT = Path(__file__).resolve().parent.parent
DB_DIR = ROOT / "db"
DB_PATH = DB_DIR / "app.db"
SCHEMA_PATH = DB_DIR / "schema.sql"
SEED_PATH = DB_DIR / "seed.sql"


def main() -> None:
    if not SCHEMA_PATH.exists():
        raise SystemExit(f"找不到 schema：{SCHEMA_PATH}")
    if not SEED_PATH.exists():
        raise SystemExit(f"找不到 seed：{SEED_PATH}")

    DB_DIR.mkdir(parents=True, exist_ok=True)

    # 清库：删掉旧库再建（重复跑不会 UNIQUE 报错）
    if DB_PATH.exists():
        DB_PATH.unlink()

    schema = SCHEMA_PATH.read_text(encoding="utf-8")
    seed = SEED_PATH.read_text(encoding="utf-8")

    with sqlite3.connect(DB_PATH) as conn:
        conn.executescript(schema)
        conn.executescript(seed)
        conn.commit()

    print(f"OK，已重建并灌入种子数据：{DB_PATH}")


if __name__ == "__main__":
    main()