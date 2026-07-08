import os
import sys
from sqlalchemy import create_engine, text, inspect

# Allow running from tools/
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

try:
    from backend.app.config import DATABASE_URL
except Exception:
    DATABASE_URL = "sqlite:///./cryptodb.sqlite"


def _column_exists(inspector, table: str, col: str) -> bool:
    return col in [c["name"] for c in inspector.get_columns(table)]


def upgrade_db() -> None:
    print(f"Connecting to {DATABASE_URL} ...")
    engine = create_engine(DATABASE_URL)
    inspector = inspect(engine)

    table = "prices_minute"
    if table not in inspector.get_table_names():
        raise RuntimeError(f"Table '{table}' not found")

    statements = []
    if not _column_exists(inspector, table, "volume_raw"):
        statements.append("ALTER TABLE prices_minute ADD COLUMN volume_raw FLOAT")
    if not _column_exists(inspector, table, "volume_base"):
        statements.append("ALTER TABLE prices_minute ADD COLUMN volume_base FLOAT")
    if not _column_exists(inspector, table, "volume_quote"):
        statements.append("ALTER TABLE prices_minute ADD COLUMN volume_quote FLOAT")

    with engine.connect() as conn:
        for sql in statements:
            print(f"Executing: {sql}")
            conn.execute(text(sql))

        # Backfill existing rows using current legacy semantics as safe baseline.
        conn.execute(text("UPDATE prices_minute SET volume_raw = volume WHERE volume_raw IS NULL"))
        conn.execute(text("UPDATE prices_minute SET volume_base = volume WHERE volume_base IS NULL"))
        conn.execute(text("UPDATE prices_minute SET volume_quote = volume * close WHERE volume_quote IS NULL"))
        conn.commit()

    if not statements:
        print("No schema changes required (columns already exist).")
    print("Volume canonical columns migration completed.")


if __name__ == "__main__":
    upgrade_db()
