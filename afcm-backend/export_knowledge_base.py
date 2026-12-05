
import csv
from pathlib import Path

from sqlalchemy import text
from app.db.session import get_sessionmaker

OUTPUT_FILE = (
    Path(__file__).resolve().parent
    / "evaluation_results"
    / "knowledge_base_export.csv"
)

def export_knowledge_base():
    OUTPUT_FILE.parent.mkdir(parents=True, exist_ok=True)

    with get_sessionmaker()() as db:
        rows = db.execute(
            text("""
                SELECT id, source, content
                FROM nutrition_chunks
                ORDER BY id
            """)
        ).fetchall()

    with open(
        OUTPUT_FILE,
        "w",
        newline="",
        encoding="utf-8"
    ) as file:
        writer = csv.writer(file)
        writer.writerow(["id", "source", "content"])

        for row in rows:
            writer.writerow(row)

    print(f"Exported {len(rows)} chunks.")
    print("Saved to:", OUTPUT_FILE)


if __name__ == "__main__":
    export_knowledge_base()
