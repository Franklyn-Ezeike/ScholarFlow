# ScholarFlow

AI learning platform: upload course PDFs/notes → hybrid-retrieval RAG tutor with **verifiable citations**, SM-2 flashcards,
timed practice exams, an explainable mastery model, a knowledge graph, a study planner and analytics.

Works in two modes: **offline** (no keys; extractive, deterministic) and **real providers** (any OpenAI-compatible endpoint incl. local Ollama, or Anthropic).
Status, and exactly what has and has not been verified: [docs/PROGRESS.md](docs/PROGRESS.md).

| Docs | |
|---|---|
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | architecture, schema, API table, RAG, algorithms/math, auth, deployment, testing, trade-offs |
| [docs/learning-guide/](docs/learning-guide/00-start-here.md) | beginner-friendly walkthrough of each subsystem |
| [eval/README.md](eval/README.md) | evaluation methodology and committed results (`eval/results/`) |

## Run locally (one command, fully offline)
Prereqs (macOS/Homebrew): `brew install postgresql@17 pgvector uv node`
```bash
./scripts/start.sh        # or double-click ScholarFlow.command
```
This creates a private Postgres in `.data/` (port 5433), applies migrations, builds the web app, and serves everything at **http://localhost:8000**
(Ctrl-C stops it). It forces offline mode: **no LLM and no network calls** analyse your documents — extraction, chunking, hashed-n-gram embeddings,
hybrid search, extractive answers with citations, heuristic card/question generation and grading all run on your machine. Your files and database stay in `.data/`.
Click "Try the demo with sample data" or register a local account.

Dev mode with hot reload: run the API (`cd apps/api && uv run uvicorn scholarflow.main:app --port 8000`) and `cd apps/web && npm run dev`.

## Optional: a local or hosted model (off by default)
Set in `apps/api/.env` (see `.env.example`), restart the API:
```bash
# Local, free: Ollama (verified)
ollama pull llama3.2:3b && ollama pull all-minilm
LLM_PROVIDER=openai  LLM_BASE_URL=http://localhost:11434/v1  LLM_MODEL=llama3.2:3b  LLM_API_KEY=ollama
EMBEDDING_PROVIDER=openai  EMBEDDING_MODEL=all-minilm  EMBEDDING_DIM=384
# OpenAI: LLM_BASE_URL=https://api.openai.com/v1, LLM_MODEL=<model>, EMBEDDING_MODEL=text-embedding-3-small (dimensions=384 is sent)
# Anthropic: LLM_PROVIDER=anthropic, LLM_MODEL=<model>, LLM_API_KEY=...  (embeddings still need an embedding provider)
```
**Changing the embedding model invalidates stored vectors** — re-process documents (`POST /api/documents/{id}/reprocess`) or recreate the DB. The column is `vector(384)`.
Not deployed anywhere; there is no cloud setup. `TASK_MODE=celery` (`celery -A scholarflow.workers.celery_app worker`) is optional and untested.

## Tests
`cd apps/api && uv run pytest` (needs `TEST_DATABASE_URL`) · `cd apps/web && npm test` · `npm run e2e` (Playwright; starts API+Vite) ·
evaluation: `cd eval && uv run --project ../apps/api python run_eval.py --help`.

## Honest limits
Verified here: offline mode end-to-end, and the real-provider path against **local Ollama only**. Docker/Compose, Celery, GitHub Actions,
Supabase and hosted OpenAI/Anthropic are implemented but **not run**. See PROGRESS.md.
