
import csv
import statistics
import time
from pathlib import Path

from sqlalchemy import text

from app.db.session import get_sessionmaker
from app.services.rag import retrieve_scored, TOP_K


ROOT = Path(__file__).resolve().parent.parent

DATA_DIR = ROOT / "evaluation_results"

TEST_FILE = DATA_DIR / "rag_test_questions.csv"

OUTPUT_FILE = DATA_DIR / "rag_evaluation_report.csv"


def get_database_statistics(db):
    print("\n========== KNOWLEDGE BASE ==========")

    total = db.execute(
        text("SELECT COUNT(*) FROM nutrition_chunks")
    ).scalar()

    print("Total chunks:", total)

    sources = db.execute(
        text("""
            SELECT source, COUNT(*)
            FROM nutrition_chunks
            GROUP BY source
        """)
    ).fetchall()

    for source, count in sources:
        print(f"{source}: {count} chunks")

    return total


def evaluate():

    if not TEST_FILE.exists():
        print("Test dataset not found:", TEST_FILE)
        return

    with get_sessionmaker()() as db:

        get_database_statistics(db)

        with open(
            TEST_FILE,
            "r",
            encoding="utf-8-sig",
            newline=""
        ) as file:

            questions = list(csv.DictReader(file))

        if not questions:
            print("No test questions found.")
            return

        precisions = []
        recalls = []
        reciprocal_ranks = []
        latencies = []

        results = []

        print("\n========== RAG EVALUATION ==========")

        for number, item in enumerate(questions, 1):

            question = item["question"].strip()

            relevant = {
                x.strip()
                for x in item["relevant_chunk_ids"].split(";")
                if x.strip()
            }

            if not question or not relevant:
                print(f"Skipping invalid test case {number}")
                continue

            start = time.perf_counter()

            retrieved = retrieve_scored(
                db,
                question,
                TOP_K
            )

            elapsed = time.perf_counter() - start

            latencies.append(elapsed)

            retrieved_ids = [
                str(chunk["id"])
                for chunk in retrieved
            ]

            relevant_retrieved = [
                chunk_id
                for chunk_id in retrieved_ids
                if chunk_id in relevant
            ]

            # Standard Precision@K uses the configured K.
            precision = len(relevant_retrieved) / TOP_K

            recall = len(relevant_retrieved) / len(relevant)

            first_rank = next(
                (
                    i for i, chunk_id in enumerate(
                        retrieved_ids, start=1
                    )
                    if chunk_id in relevant
                ),
                None
            )

            reciprocal_rank = (
                1 / first_rank if first_rank else 0
            )

            precisions.append(precision)
            recalls.append(recall)
            reciprocal_ranks.append(reciprocal_rank)

            results.append({
                "question": question,
                "retrieved_ids": ";".join(retrieved_ids),
                "relevant_ids": ";".join(sorted(relevant)),
                "relevant_retrieved": len(relevant_retrieved),
                "precision_at_5": precision,
                "recall_at_5": recall,
                "reciprocal_rank": reciprocal_rank,
                "latency_seconds": elapsed
            })

            print(f"\nQuestion {number}: {question}")
            print("Retrieved IDs:", retrieved_ids)
            print("Relevant IDs:", sorted(relevant))
            print(f"Precision@5: {precision:.4f}")
            print(f"Recall@5: {recall:.4f}")
            print(f"Reciprocal Rank: {reciprocal_rank:.4f}")
            print(f"Latency: {elapsed:.4f} seconds")

        if not results:
            print("No valid evaluation results.")
            return

        avg_precision = statistics.mean(precisions)
        avg_recall = statistics.mean(recalls)
        mrr = statistics.mean(reciprocal_ranks)

        avg_latency = statistics.mean(latencies)

        print("\n========== FINAL RAG RESULTS ==========")

        print("Valid questions:", len(results))
        print(f"Precision@5: {avg_precision:.4f}")
        print(f"Recall@5: {avg_recall:.4f}")
        print(f"MRR: {mrr:.4f}")

        print(
            f"Average retrieval latency: "
            f"{avg_latency:.4f} seconds"
        )

        print(
            f"Minimum latency: "
            f"{min(latencies):.4f} seconds"
        )

        print(
            f"Maximum latency: "
            f"{max(latencies):.4f} seconds"
        )

        if len(latencies) > 1:
            print(
                f"Latency standard deviation: "
                f"{statistics.stdev(latencies):.4f} seconds"
            )

        with open(
            OUTPUT_FILE,
            "w",
            newline="",
            encoding="utf-8"
        ) as file:

            writer = csv.DictWriter(
                file,
                fieldnames=results[0].keys()
            )

            writer.writeheader()
            writer.writerows(results)

        print("\nReport saved:", OUTPUT_FILE)


if __name__ == "__main__":
    evaluate()
