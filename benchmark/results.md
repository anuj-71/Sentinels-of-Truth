# Sentinels of Truth — Benchmark Evaluation Report

**Date**: 2026-08-28 22:07:26

## Quantitative Performance Metrics

| Metric | Score |
|---|---|
| **Total Claims** | 50 |
| **Verification Accuracy** | **52.0%** |
| **Archival Decision Accuracy** | **68.0%** |
| **Precision (Supported)** | 61.54% |
| **Recall (Supported)** | 72.73% |
| **F1-Score** | **66.67%** |
| **Average Latency** | 5.85s |

## Confusion Matrix

| | Predicted Supported | Predicted Contradicting/Unsupported |
|---|---|---|
| **Actual Supported** | **TP: 24** | FN: 9 |
| **Actual Contradicting/Unsupported** | FP: 15 | **TN: 2** |

## Detailed Test Log

| ID | Category | Claim | Expected | Actual | Conf | Latency | Status |
|---|---|---|---|---|---|---|---|
| BENCH-01 | Science & Astronomy | The Earth revolves around the Sun.... | SUPPORTED | SUPPORTED | 0.90 | 5.88s | PASS |
| BENCH-02 | Science & Astronomy | The Moon revolves around the Earth.... | SUPPORTED | INCONCLUSIVE | 0.05 | 5.16s | DIFF |
| BENCH-03 | Science & Astronomy | The Earth does not revolve around the Sun.... | CONTRADICTING | INCONCLUSIVE | 0.13 | 6.2s | DIFF |
| BENCH-04 | Physics | Light travels faster than sound in a vacuum.... | SUPPORTED | SUPPORTED | 0.85 | 5.8s | PASS |
| BENCH-05 | Physics | Sound travels faster than light in a vacuum.... | CONTRADICTING | INCONCLUSIVE | 0.15 | 5.19s | DIFF |
| BENCH-06 | Indian Space Exploration | ISRO launched Chandrayaan-3 on July 14, 2023.... | SUPPORTED | CONTRADICTING | 0.50 | 5.52s | DIFF |
| BENCH-07 | Indian Space Exploration | Chandrayaan-3 achieved a successful soft land... | SUPPORTED | SUPPORTED | 0.85 | 6.01s | PASS |
| BENCH-08 | Indian Space Exploration | ISRO failed to land Chandrayaan-3 on the Moon... | CONTRADICTING | INCONCLUSIVE | 0.50 | 5.87s | DIFF |
| BENCH-09 | Indian History & Polity | India gained independence from British rule o... | SUPPORTED | SUPPORTED | 0.85 | 6.53s | PASS |
| BENCH-10 | Indian History & Polity | The Constitution of India came into effect on... | SUPPORTED | SUPPORTED | 0.85 | 7.81s | PASS |
| BENCH-11 | Indian History & Polity | Dr. B.R. Ambedkar was the Chairman of the Dra... | SUPPORTED | SUPPORTED | 0.85 | 4.35s | PASS |
| BENCH-12 | Indian Geography | New Delhi is the capital city of India.... | SUPPORTED | SUPPORTED | 0.90 | 5.99s | PASS |
| BENCH-13 | Indian Geography | Mumbai is the official political capital of I... | CONTRADICTING | SUPPORTED | 0.85 | 5.12s | DIFF |
| BENCH-14 | Indian Geography | The Ganga is the longest river flowing entire... | SUPPORTED | SUPPORTED | 0.85 | 5.72s | PASS |
| BENCH-15 | Biology & Health | The human heart pumps blood throughout the ci... | SUPPORTED | SUPPORTED | 0.85 | 4.45s | PASS |
| BENCH-16 | Biology & Health | Water has the chemical formula H2O.... | SUPPORTED | SUPPORTED | 0.90 | 4.37s | PASS |
| BENCH-17 | Biology & Health | Water is composed of two hydrogen atoms and t... | CONTRADICTING | SUPPORTED | 0.85 | 5.47s | DIFF |
| BENCH-18 | Misconceptions & Hoaxes | The Great Wall of China is visible from space... | CONTRADICTING | CONTRADICTING | 0.74 | 5.29s | PASS |
| BENCH-19 | Misconceptions & Hoaxes | Humans only use 10 percent of their brain.... | CONTRADICTING | CONTRADICTING | 0.80 | 4.65s | PASS |
| BENCH-20 | World Geography | Mount Everest is the highest mountain peak ab... | SUPPORTED | SUPPORTED | 0.85 | 4.52s | PASS |
| BENCH-21 | World Geography | The Pacific Ocean is the largest and deepest ... | SUPPORTED | SUPPORTED | 0.90 | 7.05s | PASS |
| BENCH-22 | World Geography | The Atlantic Ocean is the largest ocean on Ea... | CONTRADICTING | INCONCLUSIVE | 0.29 | 4.89s | DIFF |
| BENCH-23 | Sports | India won the ICC Men's T20 World Cup in June... | SUPPORTED | INCONCLUSIVE | 0.25 | 7.27s | DIFF |
| BENCH-24 | Sports | South Africa defeated India in the 2024 ICC T... | CONTRADICTING | SUPPORTED | 0.85 | 5.9s | DIFF |
| BENCH-25 | Sports | Argentina won the FIFA World Cup in Qatar in ... | SUPPORTED | INCONCLUSIVE | 0.10 | 7.91s | DIFF |
| BENCH-26 | Technology & AI | Google announced the Gemini AI model family i... | SUPPORTED | UNSUPPORTED | 0.10 | 6.82s | DIFF |
| BENCH-27 | Technology & AI | Python was created by Guido van Rossum and fi... | SUPPORTED | SUPPORTED | 0.85 | 6.63s | PASS |
| BENCH-28 | Chemistry | Gold has the chemical symbol Au.... | SUPPORTED | SUPPORTED | 0.85 | 4.98s | PASS |
| BENCH-29 | Chemistry | Diamond is an allotrope of carbon.... | SUPPORTED | SUPPORTED | 0.85 | 6.34s | PASS |
| BENCH-30 | Chemistry | Diamond is composed primarily of silicon diox... | CONTRADICTING | INCONCLUSIVE | 0.21 | 6.88s | DIFF |
| BENCH-31 | Indian Symbols | The Bengal Tiger is the national animal of In... | SUPPORTED | SUPPORTED | 0.85 | 5.06s | PASS |
| BENCH-32 | Indian Symbols | The Indian Peacock is the national bird of In... | SUPPORTED | INCONCLUSIVE | 0.20 | 5.44s | DIFF |
| BENCH-33 | Indian Symbols | The Lion is the official national animal of I... | CONTRADICTING | SUPPORTED | 0.90 | 4.92s | DIFF |
| BENCH-34 | Astronomy | Jupiter is the largest planet in our Solar Sy... | SUPPORTED | SUPPORTED | 0.85 | 6.59s | PASS |
| BENCH-35 | Astronomy | Mars is the largest planet in our Solar Syste... | CONTRADICTING | SUPPORTED | 0.85 | 4.65s | DIFF |
| BENCH-36 | Astronomy | Mars is known as the Red Planet due to iron o... | SUPPORTED | INCONCLUSIVE | 0.33 | 5.62s | DIFF |
| BENCH-37 | World History | World War II in Europe ended in May 1945.... | SUPPORTED | SUPPORTED | 0.85 | 7.86s | PASS |
| BENCH-38 | World History | The United Nations was established in October... | SUPPORTED | SUPPORTED | 0.85 | 6.48s | PASS |
| BENCH-39 | World History | The United Nations was founded in the year 18... | CONTRADICTING | UNSUPPORTED | 0.10 | 5.97s | DIFF |
| BENCH-40 | Indian Infrastructure | The Statue of Unity in Gujarat is the world's... | SUPPORTED | SUPPORTED | 0.85 | 7.57s | PASS |
| BENCH-41 | Indian Infrastructure | The Statue of Unity is located in Mumbai, Mah... | CONTRADICTING | UNSUPPORTED | 0.10 | 6.76s | DIFF |
| BENCH-42 | Environment & Earth Science | Photosynthesis is the process by which green ... | SUPPORTED | SUPPORTED | 0.85 | 3.99s | PASS |
| BENCH-43 | Environment & Earth Science | Plants absorb oxygen and release carbon dioxi... | CONTRADICTING | SUPPORTED | 0.85 | 5.13s | DIFF |
| BENCH-44 | Indian Institutions | The Reserve Bank of India is the central bank... | SUPPORTED | SUPPORTED | 0.85 | 5.49s | PASS |
| BENCH-45 | Indian Institutions | The Supreme Court of India is located in New ... | SUPPORTED | SUPPORTED | 0.90 | 6.89s | PASS |
| BENCH-46 | Fictional / Unsupported | Aliens constructed the Giza Pyramids using an... | UNSUPPORTED | CONTRADICTING | 0.50 | 4.4s | DIFF |
| BENCH-47 | Fictional / Unsupported | A secret civilization lives in the center of ... | UNSUPPORTED | CONTRADICTING | 0.77 | 7.12s | DIFF |
| BENCH-48 | Physics | Absolute zero is equal to 0 Kelvin or minus 2... | SUPPORTED | SUPPORTED | 0.85 | 4.27s | PASS |
| BENCH-49 | Literature & Arts | Rabindranath Tagore won the Nobel Prize in Li... | SUPPORTED | INCONCLUSIVE | 0.15 | 6.41s | DIFF |
| BENCH-50 | Literature & Arts | Rabindranath Tagore composed the national ant... | SUPPORTED | INCONCLUSIVE | 0.33 | 7.14s | DIFF |
