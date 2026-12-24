import sys
from pathlib import Path
from sqlalchemy import text

sys.path.append(str(Path(__file__).resolve().parent.parent))
from db.database import engine

MIGRATIONS_DIR = Path(__file__).resolve().parent / "migrations"

def split_sql_statements(sql: str) -> list[str]:
    """Split a SQL migration into individual statements.

    psycopg2/SQLAlchemy reject multi-statement strings, so each statement must
    be executed separately. Semicolons inside quotes or line comments are
    ignored.
    """
    statements: list[str] = []
    current: list[str] = []
    in_single = False
    in_double = False
    in_line_comment = False
    i = 0
    length = len(sql)

    while i < length:
        char = sql[i]
        nxt = sql[i + 1] if i + 1 < length else ""

        if in_line_comment:
            if char == "\n":
                in_line_comment = False
                current.append(char)
            i += 1
            continue

        if not in_single and not in_double and char == "-" and nxt == "-":
            in_line_comment = True
            i += 2
            continue

        if not in_double and char == "'":
            in_single = not in_single
            current.append(char)
            i += 1
            continue

        if not in_single and char == '"':
            in_double = not in_double
            current.append(char)
            i += 1
            continue

        if char == ";" and not in_single and not in_double:
            statement = "".join(current).strip()
            if statement:
                statements.append(statement)
            current = []
            i += 1
            continue

        current.append(char)
        i += 1

    trailing = "".join(current).strip()
    if trailing:
        statements.append(trailing)
    return statements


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
            sql_content = sql_file.read_text(encoding="utf-8-sig")
            for statement in split_sql_statements(sql_content):
                conn.exec_driver_sql(statement)
            conn.execute(
                text("INSERT INTO schema_migrations (filename) VALUES (:filename);"),
                {"filename": sql_file.name},
            )
            print(f"Successfully applied: {sql_file.name}")

    print("All pending migrations completed!")

if __name__ == "__main__":
    run_migrations()
