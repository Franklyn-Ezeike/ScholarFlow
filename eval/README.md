# Evaluation methodology

`run_eval.py` measures the system on a **reproducible, version-controlled dataset**. Nothing here is hand-entered: every number in
`results/*.md|json` was written by the script, and each result file records the exact generator/embedder used.

```bash
# offline baseline (no keys, deterministic)
uv run --project apps/api python eval/run_eval.py --label offline-heuristic --generate 36
# real models (any OpenAI-compatible endpoint; this repo's committed run used a local Ollama)
LLM_PROVIDER=openai LLM_BASE_URL=http://localhost:11434/v1 LLM_API_KEY=ollama LLM_MODEL=llama3.2:3b \
EMBEDDING_PROVIDER=openai EMBEDDING_MODEL=all-minilm \
  uv run --project apps/api python eval/run_eval.py --label ollama-llama3.2-3b-allminilm --generate 12
```
The script **drops and recreates** the schema in `EVAL_DATABASE_URL` (default local DB `scholarflow_eval`).

## Dataset (`data/qa.jsonl`, built by `build_dataset.py`)
- Corpus: the 4 bundled lecture-note files (`apps/api/scholarflow/demo/corpus`, written for this project, ~1,400 words).
- 36 answerable questions, each with a **gold evidence string** that must occur verbatim in the named document; 6 unanswerable
  (off-topic) questions. `build_dataset.py` fails if any gold string is missing from the corpus.

## Metrics
| Metric | Definition |
|---|---|
| hit@k, MRR@6 | a retrieved chunk "hits" if it contains the gold evidence (whitespace/case-normalised). Reported for dense-only, lexical-only and hybrid (RRF) |
| Abstention gate | share of answerable questions judged `supported`, and of unanswerable questions correctly judged unsupported |
| Gold passage cited | answer cites ≥1 chunk containing the gold evidence |
| Citation precision | fraction of an answer's *verified* citations whose chunk contains the gold evidence |
| Groundedness | share of factual sentences whose cited passage lexically supports them (stem overlap ≥ 0.30) — see `services/rag.py` |
| Latency / tokens | wall time per tutor answer, time to first token, provider-reported token usage (0 offline) |
| Ingestion | per-stage ms and chunks/s for each text file and a generated 32-page PDF |

## Caveats (read before quoting numbers)
- **The corpus is tiny (21 chunks)**, so retrieval is near ceiling and differences between modes are small and not statistically meaningful.
  It validates plumbing and catches regressions; it is not a benchmark. Bring a bigger corpus to compare embedding models.
- Groundedness is a **lexical heuristic**, not an NLI/LLM judge; it penalises valid paraphrase. Treat it as a relative signal.
- "Citation precision" is measured against one gold string per question; a correct citation to another relevant passage counts as a miss.
- Only 12 + 3 questions were run end-to-end with the 3B local model (slow hardware-bound runs); no confidence intervals are reported.
- Latency/ingestion numbers are for one laptop and are not portable. No hosted-API (OpenAI/Anthropic) results exist: no keys were available.
