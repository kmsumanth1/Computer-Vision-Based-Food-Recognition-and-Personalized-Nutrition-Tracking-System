
import csv
import json
import math
import os
import statistics
from pathlib import Path

# Project root: afcm-backend
ROOT = Path(__file__).resolve().parent.parent

# Evaluation input files
DATA_DIR = ROOT / "evaluation_results"
DATA_DIR.mkdir(exist_ok=True)

FOOD_FILE = DATA_DIR / "food_predictions.csv"
RAG_FILE = DATA_DIR / "rag_retrieval.csv"
LLM_FILE = DATA_DIR / "llm_answers.csv"
LATENCY_FILE = DATA_DIR / "latency.csv"

# --------------------------------------------------
# Utility functions
# --------------------------------------------------

def create_template(path, headers):
    if not path.exists():
        with open(path, "w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow(headers)
        print(f"[CREATED] {path}")


def read_csv(path):
    if not path.exists():
        return []

    with open(path, "r", newline="", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def parse_ids(value):
    if not value:
        return set()
    return {
        item.strip()
        for item in value.split(";")
        if item.strip()
    }


# --------------------------------------------------
# 1. Food recognition evaluation
# --------------------------------------------------

def evaluate_food_recognition():
    rows = read_csv(FOOD_FILE)

    print("\n========== FOOD RECOGNITION ==========")

    if not rows:
        print("No food prediction data available.")
        return

    required = {"actual", "predicted"}
    if not required.issubset(rows[0].keys()):
        print("Required columns: actual,predicted")
        return

    labels = sorted(set(
        row["actual"].strip() for row in rows
        if row["actual"].strip()
    ))

    if not labels:
        print("No valid labels found.")
        return

    correct = sum(
        row["actual"].strip().lower()
        == row["predicted"].strip().lower()
        for row in rows
    )

    accuracy = correct / len(rows) * 100

    precision_scores = []
    recall_scores = []
    f1_scores = []

    for label in labels:
        tp = sum(
            r["actual"].strip().lower() == label.lower()
            and r["predicted"].strip().lower() == label.lower()
            for r in rows
        )

        fp = sum(
            r["actual"].strip().lower() != label.lower()
            and r["predicted"].strip().lower() == label.lower()
            for r in rows
        )

        fn = sum(
            r["actual"].strip().lower() == label.lower()
            and r["predicted"].strip().lower() != label.lower()
            for r in rows
        )

        precision = tp / (tp + fp) if tp + fp else 0
        recall = tp / (tp + fn) if tp + fn else 0

        f1 = (
            2 * precision * recall / (precision + recall)
            if precision + recall else 0
        )

        precision_scores.append(precision)
        recall_scores.append(recall)
        f1_scores.append(f1)

    print(f"Total test images : {len(rows)}")
    print(f"Correct predictions: {correct}")
    print(f"Incorrect predictions: {len(rows) - correct}")
    print(f"Accuracy          : {accuracy:.2f}%")
    print(f"Macro Precision   : {statistics.mean(precision_scores):.4f}")
    print(f"Macro Recall      : {statistics.mean(recall_scores):.4f}")
    print(f"Macro F1-score    : {statistics.mean(f1_scores):.4f}")


# --------------------------------------------------
# 2. RAG retrieval evaluation
# --------------------------------------------------

def evaluate_rag():
    rows = read_csv(RAG_FILE)

    print("\n========== RAG RETRIEVAL ==========")

    if not rows:
        print("No RAG retrieval data available.")
        return

    required = {"relevant_chunk_ids", "retrieved_chunk_ids"}
    if not required.issubset(rows[0].keys()):
        print("Required columns: relevant_chunk_ids,retrieved_chunk_ids")
        return

    precisions = []
    recalls = []
    reciprocal_ranks = []

    for row in rows:
        relevant = parse_ids(row["relevant_chunk_ids"])
        retrieved = parse_ids(row["retrieved_chunk_ids"])

        if not relevant or not retrieved:
            continue

        retrieved_order = [
            x.strip()
            for x in row["retrieved_chunk_ids"].split(";")
            if x.strip()
        ]

        hits = relevant.intersection(retrieved)

        precisions.append(len(hits) / len(retrieved_order))
        recalls.append(len(hits) / len(relevant))

        rank = next(
            (
                i for i, chunk in enumerate(retrieved_order, 1)
                if chunk in relevant
            ),
            None
        )

        reciprocal_ranks.append(1 / rank if rank else 0)

    if not precisions:
        print("No valid retrieval test cases.")
        return

    print(f"Valid queries : {len(precisions)}")
    print(f"Precision@K   : {statistics.mean(precisions):.4f}")
    print(f"Recall@K      : {statistics.mean(recalls):.4f}")
    print(f"MRR           : {statistics.mean(reciprocal_ranks):.4f}")


# --------------------------------------------------
# 3. LLM answer evaluation
# --------------------------------------------------

def evaluate_llm():
    rows = read_csv(LLM_FILE)

    print("\n========== LLM ANSWER EVALUATION ==========")

    if not rows:
        print("No LLM answer evaluation data available.")
        return

    if "correct" not in rows[0]:
        print("Required column: correct")
        return

    valid = [
        row["correct"].strip().lower()
        for row in rows
        if row["correct"].strip().lower() in
        ("true", "false", "1", "0", "yes", "no")
    ]

    if not valid:
        print("No manually evaluated answers found.")
        return

    correct = sum(
        value in ("true", "1", "yes")
        for value in valid
    )

    print(f"Evaluated answers: {len(valid)}")
    print(f"Correct answers  : {correct}")
    print(f"Incorrect answers: {len(valid) - correct}")
    print(f"Answer accuracy  : {correct / len(valid) * 100:.2f}%")


# --------------------------------------------------
# 4. Latency evaluation
# --------------------------------------------------

def evaluate_latency():
    rows = read_csv(LATENCY_FILE)

    print("\n========== PERFORMANCE EVALUATION ==========")

    if not rows:
        print("No latency measurements available.")
        return

    values = []

    for row in rows:
        try:
            value = float(row["seconds"])
            if math.isfinite(value) and value >= 0:
                values.append(value)
        except (ValueError, KeyError):
            continue

    if not values:
        print("No valid latency measurements.")
        return

    print(f"Number of measurements: {len(values)}")
    print(f"Average latency       : {statistics.mean(values):.4f} sec")
    print(f"Minimum latency       : {min(values):.4f} sec")
    print(f"Maximum latency       : {max(values):.4f} sec")

    if len(values) > 1:
        print(f"Std deviation         : {statistics.stdev(values):.4f} sec")


# --------------------------------------------------
# 5. Model directory size
# --------------------------------------------------

def directory_size(path):
    total = 0

    if not path.exists():
        return 0

    for file in path.rglob("*"):
        if file.is_file():
            try:
                total += file.stat().st_size
            except OSError:
                pass

    return total


def evaluate_model_size():
    print("\n========== MODEL STORAGE SIZE ==========")

    for folder_name in ("models", "ml"):
        folder = ROOT / folder_name

        if folder.exists():
            size = directory_size(folder)
            print(
                f"{folder_name}/ size: "
                f"{size / (1024 * 1024):.2f} MB"
            )


# --------------------------------------------------
# 6. Dataset statistics
# --------------------------------------------------

def evaluate_dataset():
    print("\n========== EVALUATION DATASET ==========")

    for filename, headers in [
        (FOOD_FILE, ["actual", "predicted"]),
        (RAG_FILE, ["relevant_chunk_ids", "retrieved_chunk_ids"]),
        (LLM_FILE, ["question", "expected_answer", "actual_answer", "correct"]),
        (LATENCY_FILE, ["seconds"])
    ]:
        create_template(filename, headers)

    print("Food test cases :", len(read_csv(FOOD_FILE)))
    print("RAG test cases  :", len(read_csv(RAG_FILE)))
    print("LLM test cases  :", len(read_csv(LLM_FILE)))
    print("Latency records :", len(read_csv(LATENCY_FILE)))


# --------------------------------------------------
# MAIN
# --------------------------------------------------

if __name__ == "__main__":

    print("\n" + "=" * 55)
    print(" NutriVision AI - EVALUATION REPORT")
    print("=" * 55)

    evaluate_dataset()
    evaluate_model_size()
    evaluate_food_recognition()
    evaluate_rag()
    evaluate_llm()
    evaluate_latency()

    print("\n" + "=" * 55)
    print(" EVALUATION COMPLETED")
    print("=" * 55)
    print(f"Results folder: {DATA_DIR}")
