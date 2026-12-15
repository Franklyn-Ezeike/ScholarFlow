# ScholarFlow — Progress (honest status)

## Built and verified (I ran these)
- **Backend** (FastAPI, SQLAlchemy, Alembic, Postgres 18 + pgvector): 85 pytest tests; `ruff` and `mypy` clean.
  Auth, per-user isolation, upload validation, PDF/text ingestion, hybrid search (vector + FTS, RRF), SSE tutor with citation
  verification, prompt-injection handling, SM-2, mastery, planner, exams, graph, demo seed, rate limiting, provider clients, structured-output repair.
- **Frontend**: all screens implemented; `tsc`, `eslint`, `vite build`, 2 vitest tests pass.
- **E2E (Playwright, 6 tests passing)** against the real API + UI in offline demo mode: auth guard, upload→index→search→cited tutor answer
  (and refusal of an unrelated question), invalid upload, flashcards+exam+mastery+analytics, graph, theme.
- **Real-provider path, verified against local Ollama only** (`llama3.2:3b` + `all-minilm`, via the OpenAI-compatible client): real 384-d embeddings,
  streaming cited tutor, abstention with general knowledge labelled, LLM graph extraction, card/exam generation and LLM grading.
- **Evaluation suite** (`eval/`): 36 answerable + 6 unanswerable questions over a bundled corpus. Results committed in `eval/results/`
  (offline: hybrid hit@1 0.972; Ollama: hybrid hit@1 0.972, end-to-end gold-passage-cited 1.0 on 12 questions, groundedness 0.57, p50 latency 5.6 s).
- **Docs**: `docs/ARCHITECTURE.md`, `docs/learning-guide/`, `eval/README.md`, README.

- **Local one-command launcher** (`scripts/start.sh`): verified — creates its own Postgres, migrates, serves the built web app + API on :8000 in forced-offline mode; an upload of a 256-page PDF ingested in ~1.4 s.

## NOT verified (implemented, never run)
- Docker/Compose, Celery worker path, GitHub Actions (including the new e2e job) — no Docker on the dev machine.
- Supabase auth/storage — no project available.
- Hosted OpenAI and Anthropic APIs — only mocked-HTTP tests plus the Ollama run. No hosted-model numbers exist; none are claimed.

## Known limits
- Eval corpus is tiny (21 chunks) — retrieval numbers are near ceiling and **not** evidence of performance at scale. Groundedness is a lexical heuristic.
- The 3B local model sometimes omits citations/invents details (the grounding report flags it), and rarely produces short-answer questions.
- Embedder change requires re-processing documents (fixed `vector(384)`).
- Offline mode: hashed n-gram embeddings (no synonymy); graph from heuristics includes some generic terms.
- Token in localStorage (XSS trade-off); `legacy-peer-deps` in apps/web/.npmrc; eval uses `scholarflow_eval` DB which it drops and recreates.
