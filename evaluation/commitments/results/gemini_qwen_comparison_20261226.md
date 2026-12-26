# Qwen / Gemini commitments comparison

Execution date: 2026-12-26

Gemini model: `gemini-3.5-flash-lite`

Qwen model: `qwen3:4b-instruct`

The Gemini baseline received 20 cases. Three requests (G01, G02, G14) initially
failed with an SSL EOF transport error. Re-running only those cases succeeded,
and no invalid JSON result was observed. The 20-case merged Gemini result below
uses the successful retry for those three cases.

The Qwen run received 20 cases and used Gemini fallback for G05 and G08. The
fallback cases were primary-Qwen failures/invalid-output cases and are identified
in the timestamped Qwen result.

| Metric | Qwen (fallback enabled) | Gemini (20-case merged) |
|---|---:|---:|
| Cases completed | 20 | 20 |
| Precision | 0.7778 | 0.8947 |
| Recall | 0.7778 | 0.9444 |
| F1 | 0.7778 | 0.9189 |
| Owner accuracy | 0.9333 | 1.0000 |
| Average response time | 8.479s (includes fallback cases) | 4.495s |
| Median response time | 2.668s | 4.094s |
| Failed requests | 0 | 0 after retries |
| Invalid outputs | 0 in final Qwen run | 0 |

## G01-G08

| Metric | Qwen | Gemini |
|---|---:|---:|
| F1 | 0.8333 | 0.8333 |
| Owner accuracy | 1.0000 | 1.0000 |
| Average response time | 17.098s | 4.709s |

## G09-G20 independent

| Metric | Qwen | Gemini |
|---|---:|---:|
| F1 | 0.7500 | 0.9600 |
| Owner accuracy | 0.9000 | 1.0000 |
| Average response time | 2.732s | 4.352s |
| Median response time | 2.662s | 4.037s |

## Interpretation

Gemini scored higher on the independent set and owner accuracy. Qwen was faster
on independent cases in this run, but the difference should not be used as a
provider-replacement decision alone. Gemini's baseline has transport retries,
and the free-tier quota and network behavior may vary. Qwen fallback usage for
G05/G08 should be repeated and documented before changing production routing.

## Source runs

- Qwen: `evaluation/commitments/results/runs/20261226T225016Z/`
- Gemini: `evaluation/commitments/results/runs/20261226T224725Z/`
- Gemini retry: `evaluation/commitments/results/runs/20261226T224940Z/`
