
"""
RAG Retrieval Evaluation
NutriVision AI 

Metrics:
- Precision@5
- Recall@5
- Mean Reciprocal Rank (MRR)
- Average retrieval latency
- Median retrieval latency

Relevance labels are supplied manually by the evaluator.
"""

import csv
import statistics
import time
from pathlib import Path

from app.db.session import get_sessionmaker
from app.services.rag import retrieve_scored, TOP_K


QUESTIONS = [
    "How much protein does dal contain?",
    "What are the nutritional values of chapati?",
    "Which foods are good sources of dietary fibre?",
    "How can I reduce my daily calorie intake?",
    "What are healthy sources of protein in Indian food?",
    "How many calories are present in rice?",
    "What is the importance of drinking water?",
    "How can I maintain a balanced diet?",
    "Are fried foods high in calories?",
    "How much protein should a healthy adult consume daily?"
]


def evaluate_question(db, question):

    print("\n" + "=" * 70)
    print("QUESTION:", question)
    print("=" * 70)

    start = time.perf_counter()

    results = retrieve_scored(
        db,
        question,
        k=TOP_K
    )

    latency = time.perf_counter() - start

    if not results:
        print("No relevant chunks retrieved.")
        return None

    print("\nRetrieved chunks:")

    for rank, item in enumerate(results, start=1):

        print(
            f"\nRank: {rank}"
            f"\nChunk ID: {item['id']}"
            f"\nSource: {item['source']}"
            f"\nDistance: {item['distance']:.5f}"
            f"\nContent: {item['content'][:250]}"
        )

    print("\nEnter the IDs of relevant chunks.")
    print("Separate multiple IDs with commas.")
    print("Example: 12,15,21")
    print("Enter 0 if none are relevant.")

    raw = input("Relevant chunk IDs: ").strip()

    relevant_ids = {
        x.strip()
        for x in raw.split(",")
        if x.strip() and x.strip() != "0"
    }

    retrieved_ids = [
        item["id"]
        for item in results
    ]

    # Precision@5 uses 5 as the fixed denominator.
    relevant_retrieved = sum(
        1 for chunk_id in retrieved_ids
        if chunk_id in relevant_ids
    )

    precision = relevant_retrieved / TOP_K

    # Recall@5 uses the number of manually labelled relevant chunks.
    recall = (
        relevant_retrieved / len(relevant_ids)
        if relevant_ids
        else None
    )

    # Reciprocal rank of the first relevant result.
    reciprocal_rank = 0.0

    for rank, chunk_id in enumerate(
        retrieved_ids,
        start=1
    ):
        if chunk_id in relevant_ids:
            reciprocal_rank = 1.0 / rank
            break

    print("\nQuestion evaluation:")
    print(f"Precision@5: {precision:.4f}")
    print(
        "Recall@5:",
        f"{recall:.4f}" if recall is not None else "N/A"
    )
    print(f"Reciprocal Rank: {reciprocal_rank:.4f}")
    print(f"Retrieval latency: {latency:.4f} seconds")

    return {
        "question": question,
        "retrieved_ids": ",".join(retrieved_ids),
        "relevant_ids": ",".join(sorted(relevant_ids)),
        "precision_at_5": precision,
        "recall_at_5": recall,
        "reciprocal_rank": reciprocal_rank,
        "latency_seconds": latency
    }


def main():

    print("\nNutriVision AI")
    print("RAG RETRIEVAL EVALUATION")
    print("=" * 70)

    records = []

    with get_sessionmaker()() as db:

        for index, question in enumerate(
            QUESTIONS,
            start=1
        ):

            print(
                f"\nEvaluating question {index}/{len(QUESTIONS)}"
            )

            result = evaluate_question(
                db,
                question
            )

            if result is not None:
                records.append(result)

    if not records:
        print("\nNo evaluation results generated.")
        return

    # Calculate metrics only where relevance labels exist.
    precision_values = [
        r["precision_at_5"]
        for r in records
    ]

    recall_values = [
        r["recall_at_5"]
        for r in records
        if r["recall_at_5"] is not None
    ]

    mrr_values = [
        r["reciprocal_rank"]
        for r in records
    ]

    latencies = [
        r["latency_seconds"]
        for r in records
    ]

    mean_precision = statistics.mean(
        precision_values
    )

    mean_recall = (
        statistics.mean(recall_values)
        if recall_values else None
    )

    mrr = statistics.mean(
        mrr_values
    )

    avg_latency = statistics.mean(
        latencies
    )

    median_latency = statistics.median(
        latencies
    )

    # Export detailed results.
    output_file = (
        Path(__file__).resolve().parent
        / "rag_evaluation_results.csv"
    )

    with output_file.open(
        "w",
        newline="",
        encoding="utf-8"
    ) as file:

        writer = csv.DictWriter(
            file,
            fieldnames=list(records[0].keys())
        )

        writer.writeheader()
        writer.writerows(records)

    print("\n" + "=" * 70)
    print("FINAL RAG EVALUATION RESULTS")
    print("=" * 70)

    print(f"Evaluated questions: {len(records)}")

    print(
        f"Mean Precision@5: {mean_precision:.4f}"
    )

    print(
        "Mean Recall@5:",
        f"{mean_recall:.4f}" if mean_recall is not None else "N/A"
    )

    print(f"Mean Reciprocal Rank: {mrr:.4f}")

    print(
        f"Average Retrieval Latency: {avg_latency:.4f} seconds"
    )

    print(
        f"Median Retrieval Latency: {median_latency:.4f} seconds"
    )

    print("\nCSV saved at:")
    print(output_file)

    print("\nEvaluation completed successfully.")


if __name__ == "__main__":
    main()
