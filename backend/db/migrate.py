import sys
from pathlib import Path
from sqlalchemy import text

sys.path.append(str(Path(__file__).resolve().parent.parent))
from db.database import engine

MIGRATIONS_DIR = Path(__file__).resolve().parent / "migrations"

def ensure_migrations_table(conn) -> None:
    conn.execute(
        text(
            """
            CREATE TABLE IF NOT EXISTS schema_migrations (
                id SERIAL PRIMARY KEY,
                filename VARCHAR(255) UNIQUE NOT NULL,
                applied_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
            );
            """
        )
    )

def get_applied_migrations(conn) -> set[str]:
    result = conn.execute(text("SELECT filename FROM schema_migrations;"))
    return {row[0] for row in result}

def run_migrations() -> None:
    sql_files = sorted(MIGRATIONS_DIR.glob("*.sql"))
    if not sql_files:
        print("No .sql migration files found.")
        return

    with engine.begin() as conn:
        ensure_migrations_table(conn)
        applied = get_applied_migrations(conn)

        pending = [f for f in sql_files if f.name not in applied]
        if not pending:
            print("Database is up to date. No pending migrations.")
            return

        for sql_file in pending:
            print(f"Applying migration: {sql_file.name}...")
            sql_content = sql_file.read_text(encoding="utf-8")
            conn.exec_driver_sql(sql_content)
            conn.execute(
                text("INSERT INTO schema_migrations (filename) VALUES (:filename);"),
                {"filename": sql_file.name},
            )
            print(f"Successfully applied: {sql_file.name}")

    print("All pending migrations completed!")

if __name__ == "__main__":
    run_migrations()
