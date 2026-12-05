
from sqlalchemy import text
from app.db.session import get_sessionmaker


def main():

    with get_sessionmaker()() as db:

        print("\n===== KNOWLEDGE BASE STATISTICS =====")

        total = db.execute(
            text("SELECT COUNT(*) FROM nutrition_chunks")
        ).scalar()

        print("Total chunks:", total)

        rows = db.execute(
            text("""
                SELECT source, COUNT(*)
                FROM nutrition_chunks
                GROUP BY source
            """)
        ).fetchall()

        for source, count in rows:
            print(f"{source}: {count}")

        print("\n===== CHUNK DETAILS =====")

        chunks = db.execute(
            text("""
                SELECT id, source, content
                FROM nutrition_chunks
                ORDER BY id
            """)
        ).fetchall()

        for chunk in chunks:
            print(
                f"\nID: {chunk.id}"
                f"\nSource: {chunk.source}"
                f"\nContent: {chunk.content[:150]}"
            )


if __name__ == "__main__":
    main()
