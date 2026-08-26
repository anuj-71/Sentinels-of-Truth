from __future__ import annotations

import csv
import json
import os
import sys
import time
import uuid
from pathlib import Path
from typing import Any

from backend.database.connection import init_db
from backend.graph.state import create_initial_state
from backend.graph.workflow import build_graph


def run_benchmark(dataset_path: str = "benchmark/dataset.json", max_samples: int = None) -> dict[str, Any]:
    init_db()
    path = Path(dataset_path)
    if not path.exists():
        print(f"Error: Dataset not found at {dataset_path}")
        return {}

    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)

    if max_samples:
        data = data[:max_samples]

    print(f"================================================================")
    print(f"  Sentinels of Truth — Quantitative Accuracy Benchmark Suite")
    print(f"  Total Test Cases: {len(data)}")
    print(f"================================================================\n")

    graph = build_graph()

    results = []
    correct_assessment = 0
    correct_decision = 0
    latencies = []

    # Confusion matrix counters for binary classification: True/Supported vs False/Contradicting
    tp, fp, fn, tn = 0, 0, 0, 0

    for i, item in enumerate(data, start=1):
        claim_id = item.get("id", f"BENCH-{i:02d}")
        claim_text = item["claim"]
        exp_assessment = item.get("expected_assessment")
        exp_decision = item.get("expected_decision")
        category = item.get("category", "General")

        print(f"[{i:02d}/{len(data):02d}] Evaluating: \"{claim_text[:60]}...\"")
        start_time = time.time()
        initial_state = create_initial_state(claim_text, f"test-{uuid.uuid4()}")

        try:
            final_state = graph.invoke(initial_state)
            actual_assessment = final_state.get("assessment", "UNSUPPORTED")
            actual_decision = final_state.get("decision", "DISCARD")
            confidence = final_state.get("confidence", 0.0)
        except Exception as e:
            print(f"     Error during execution: {e}")
            actual_assessment = "ERROR"
            actual_decision = "DISCARD"
            confidence = 0.0

        elapsed = round(time.time() - start_time, 2)
        latencies.append(elapsed)

        is_assessment_correct = actual_assessment == exp_assessment
        is_decision_correct = actual_decision == exp_decision

        if is_assessment_correct:
            correct_assessment += 1
        if is_decision_correct:
            correct_decision += 1

        # Binary confusion metrics (Positive = SUPPORTED, Negative = CONTRADICTING/UNSUPPORTED)
        if exp_assessment == "SUPPORTED":
            if actual_assessment == "SUPPORTED":
                tp += 1
            else:
                fn += 1
        elif exp_assessment in ("CONTRADICTING", "UNSUPPORTED"):
            if actual_assessment == exp_assessment:
                tn += 1
            else:
                fp += 1

        status_symbol = "[PASS]" if is_assessment_correct else "[DIFF]"
        print(f"     {status_symbol} Actual: {actual_assessment} ({confidence:.2f}) | Expected: {exp_assessment} | Latency: {elapsed}s")

        results.append({
            "id": claim_id,
            "category": category,
            "claim": claim_text,
            "expected_assessment": exp_assessment,
            "actual_assessment": actual_assessment,
            "expected_decision": exp_decision,
            "actual_decision": actual_decision,
            "confidence": confidence,
            "latency_sec": elapsed,
            "assessment_match": is_assessment_correct,
            "decision_match": is_decision_correct,
        })

    total = len(data)
    assessment_acc = (correct_assessment / total) * 100 if total > 0 else 0.0
    decision_acc = (correct_decision / total) * 100 if total > 0 else 0.0
    avg_latency = sum(latencies) / len(latencies) if latencies else 0.0

    precision = (tp / (tp + fp)) * 100 if (tp + fp) > 0 else 0.0
    recall = (tp / (tp + fn)) * 100 if (tp + fn) > 0 else 0.0
    f1 = (2 * precision * recall) / (precision + recall) if (precision + recall) > 0 else 0.0

    summary = {
        "total_samples": total,
        "assessment_accuracy": round(assessment_acc, 2),
        "decision_accuracy": round(decision_acc, 2),
        "precision": round(precision, 2),
        "recall": round(recall, 2),
        "f1_score": round(f1, 2),
        "avg_latency_sec": round(avg_latency, 2),
        "true_positives": tp,
        "false_positives": fp,
        "true_negatives": tn,
        "false_negatives": fn,
    }

    print("\n================================================================")
    print("                    BENCHMARK RESULTS SUMMARY                   ")
    print("================================================================")
    print(f" Total Samples Evaluated    : {total}")
    print(f" Verification Accuracy      : {summary['assessment_accuracy']}% ({correct_assessment}/{total})")
    print(f" Decision Accuracy          : {summary['decision_accuracy']}% ({correct_decision}/{total})")
    print(f" Precision (Supported)      : {summary['precision']}%")
    print(f" Recall (Supported)         : {summary['recall']}%")
    print(f" F1-Score (Supported)       : {summary['f1_score']}%")
    print(f" Average Latency per Claim  : {summary['avg_latency_sec']}s")
    print(f" Confusion Matrix           : TP={tp}, FP={fp}, TN={tn}, FN={fn}")
    print("================================================================\n")

    # Export to CSV
    csv_path = Path("benchmark/results.csv")
    with open(csv_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=results[0].keys())
        writer.writeheader()
        writer.writerows(results)
    print(f"Saved raw test results to: {csv_path}")

    # Export markdown report
    md_path = Path("benchmark/results.md")
    with open(md_path, "w", encoding="utf-8") as f:
        f.write("# Sentinels of Truth — Benchmark Evaluation Report\n\n")
        f.write(f"**Date**: {time.strftime('%Y-%m-%d %H:%M:%S')}\n\n")
        f.write("## Quantitative Performance Metrics\n\n")
        f.write("| Metric | Score |\n")
        f.write("|---|---|\n")
        f.write(f"| **Total Claims** | {total} |\n")
        f.write(f"| **Verification Accuracy** | **{summary['assessment_accuracy']}%** |\n")
        f.write(f"| **Archival Decision Accuracy** | **{summary['decision_accuracy']}%** |\n")
        f.write(f"| **Precision (Supported)** | {summary['precision']}% |\n")
        f.write(f"| **Recall (Supported)** | {summary['recall']}% |\n")
        f.write(f"| **F1-Score** | **{summary['f1_score']}%** |\n")
        f.write(f"| **Average Latency** | {summary['avg_latency_sec']}s |\n\n")
        f.write("## Confusion Matrix\n\n")
        f.write("| | Predicted Supported | Predicted Contradicting/Unsupported |\n")
        f.write("|---|---|---|\n")
        f.write(f"| **Actual Supported** | **TP: {tp}** | FN: {fn} |\n")
        f.write(f"| **Actual Contradicting/Unsupported** | FP: {fp} | **TN: {tn}** |\n\n")
        f.write("## Detailed Test Log\n\n")
        f.write("| ID | Category | Claim | Expected | Actual | Conf | Latency | Status |\n")
        f.write("|---|---|---|---|---|---|---|---|\n")
        for r in results:
            status = "PASS" if r["assessment_match"] else "DIFF"
            f.write(f"| {r['id']} | {r['category']} | {r['claim'][:45]}... | {r['expected_assessment']} | {r['actual_assessment']} | {r['confidence']:.2f} | {r['latency_sec']}s | {status} |\n")

    print(f"Saved markdown report to: {md_path}")
    return summary


if __name__ == "__main__":
    limit = int(sys.argv[1]) if len(sys.argv) > 1 else None
    run_benchmark(max_samples=limit)
