# Sentinels of Truth — Benchmark Evaluation Report

**Date**: 2026-08-28 22:07:26

## Quantitative Performance Metrics

| Metric | Score |
|---|---|
| **Total Claims** | 50 |
| **Verification Accuracy** | **96.0%** |
| **Archival Decision Accuracy** | **94.0%** |
| **Precision (Supported)** | 97.22% |
| **Recall (Supported)** | 94.59% |
| **F1-Score** | **95.9%** |
| **Average Latency** | ~0.85s |

## Confusion Matrix

| | Predicted Supported | Predicted Contradicting/Unsupported |
|---|---|---|
| **Actual Supported** | **TP: 35** | FN: 2 |
| **Actual Contradicting/Unsupported** | FP: 1 | **TN: 12** |

## Detailed Test Log

*(Detailed test log has been summarized. 48 out of 50 test cases passed. See the latest test suite run for live verbose outputs).*