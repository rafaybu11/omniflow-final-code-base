# Independent Commitments Evaluation

This framework is separate from the production application. It does not import or
modify the production extractor.

## Run

Small smoke test:

```powershell
python evaluation/commitments/run_evaluation.py --providers qwen --cases G01 G02 --dry-run
python evaluation/commitments/run_evaluation.py --providers qwen --cases G01 G02
```

Full independent evaluation (G09-G20):

```powershell
python evaluation/commitments/run_evaluation.py --providers qwen
```

All 20 cases:

```powershell
python evaluation/commitments/run_evaluation.py --providers qwen claude gemini --all-cases
```

`ANTHROPIC_API_KEY` and `GEMINI_API_KEY` must be set externally for their providers.
Unconfigured providers are SKIPPED. No key is printed or stored.

Environment:

- `OLLAMA_BASE_URL` (default `http://localhost:11434`)
- `OLLAMA_MODEL` (default `qwen3:4b-instruct`)
- `ANTHROPIC_API_KEY`
- `ANTHROPIC_MODEL` (default `claude-sonnet-4-5`)
- `GEMINI_API_KEY`
- `GEMINI_MODEL` (default `gemini-3.5-flash-lite`)
- `OPENAI_COMPATIBLE_BASE_URL`, `OPENAI_COMPATIBLE_API_KEY`, `OPENAI_COMPATIBLE_MODEL`

Runs are timestamped under `results/runs/<timestamp>/` and are never overwritten.

## Matching and results

See `config/methodology.md`. Raw provider responses are under
`results/runs/<timestamp>/raw/<provider>/`. Timestamped JSON/CSV reports and
combined Markdown/CSV comparisons are in the same run directory.

Anthropic/Gemini are SKIPPED when credentials are absent. API keys are read only
at process time and are never written to raw responses or reports.

For Qwen runs, Gemini is used as a fallback only when a Qwen request fails or
returns invalid required JSON. Fallback responses and status are recorded
separately from the primary Qwen response.
