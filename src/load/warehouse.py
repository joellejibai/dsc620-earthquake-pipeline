
import sqlite3

from src.config import DATABASE_PATH


SCHEMA_PATH = __import__("pathlib").Path(__file__).with_name(
    "schema.sql"
)


def initialize_database():
    """Create the SQLite warehouse and its tables."""

    DATABASE_PATH.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    connection = sqlite3.connect(DATABASE_PATH)

    try:
        connection.execute("PRAGMA foreign_keys = ON")

        schema = SCHEMA_PATH.read_text(
            encoding="utf-8"
        )

        connection.executescript(schema)
        connection.commit()

        tables = connection.execute(
            """
            SELECT name
            FROM sqlite_master
            WHERE type = 'table'
            ORDER BY name
            """
        ).fetchall()

        print("\n========== WAREHOUSE SCHEMA ==========")
        print(f"Database: {DATABASE_PATH}")

        for table in tables:
            print(f"Table created: {table[0]}")

        print(f"\nTotal tables: {len(tables)}")
        print("Warehouse initialized successfully.")

    finally:
        connection.close()


if __name__ == "__main__":
    initialize_database()
