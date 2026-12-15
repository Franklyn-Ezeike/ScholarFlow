# ScholarFlow: resume and interview material

Every number below comes from a run in this repo (see `eval/results/`, `docs/PROGRESS.md`). Don't add claims that aren't verified there.

## One-liner
Full-stack AI study platform that turns a student's own documents into a citation-verified RAG tutor, spaced-repetition flashcards, adaptive practice exams, a knowledge graph and a study planner. It runs entirely locally, with no LLM required.

## Resume bullets (pick 4–6)
**ScholarFlow: AI learning platform** · Python, FastAPI, PostgreSQL/pgvector, React, TypeScript
- Built a full-stack RAG learning platform (FastAPI, SQLAlchemy, Alembic, Postgres + pgvector; React/TypeScript/Tailwind) with 49 REST endpoints, per-user data isolation, upload validation and rate limiting.
- Designed hybrid retrieval that fuses pgvector cosine search with Postgres full-text search through Reciprocal Rank Fusion, plus an explainable abstention gate that refuses questions the documents don't cover. On a 36-question labelled set it reached hit@1 0.97 / MRR 0.99, and the abstention gate correctly refused all 6 unanswerable questions while accepting all 36 answerable ones (small, bundled corpus).
- Implemented citation verification: answers stream over SSE, then every `[S#]` is checked against the retrieved passages, fabricated citations are stripped, and each sentence gets a lexical groundedness score shown to the user.
- Mitigated prompt injection in retrieved text by sanitizing control characters, flagging suspicious passages at ingestion, delimiting sources in tags the document can't close, and verifying model output afterwards.
- Implemented SM-2 spaced repetition, a Beta-Bernoulli mastery model with recency decay and per-source/difficulty weights (each score is explainable in the UI), and a stride-scheduled study planner. These are pure functions covered by unit tests.
- Built a swappable generator layer: a schema-validated LLM path (JSON validation, repair retry, per-item leniency) and a deterministic offline path. The same features run on both, and the real-model path was verified against a local Ollama model.
- Built an evaluation harness with a reproducible dataset measuring retrieval accuracy, citation precision, groundedness, latency, token use and ingestion throughput. Results are committed with their caveats. Ingestion processed a 256-page textbook in about 1.4 s.
- Tested with 85 pytest tests on real Postgres (schema built via Alembic), 6 Playwright end-to-end tests, Vitest, ruff, mypy and strict TypeScript, with a GitHub Actions workflow.

## 30-second pitch
"ScholarFlow lets you upload course notes or PDFs and study from them. The tutor retrieves passages with a hybrid of vector and keyword search, answers with citations, and then checks those citations itself, so you can click through to the exact source. Around that sit flashcards with spaced repetition, timed exams, a mastery model that explains its scores, a concept graph and a study planner. I built it to work without any cloud LLM, so documents never leave the machine. The AI layer is pluggable if you want a local or hosted model."

## Architecture in brief
React SPA → FastAPI (typed schemas, OpenAPI → generated TS types) → Postgres/pgvector (HNSW cosine index + generated `tsvector` GIN index). Ingestion: validate → extract (PyMuPDF) → clean → structure-aware chunking → embed → store, with progress and errors tracked per document. Background work runs inline or via Celery. Full detail: `docs/ARCHITECTURE.md`.

## Decisions you can talk about
- **Hybrid over dense-only:** on the eval, hit@1 was 0.86 for lexical-only and 0.92 for dense-only, against 0.97 for hybrid (small corpus, so treat as indicative). I found a real bug along the way (section headings weren't indexed and hyphenated terms were dropped from full-text search) and fixed it.
- **Verify, don't trust:** the model's citations are checked in code, not taken on faith. Abstaining is never penalized.
- **Offline-first:** a deterministic heuristic generator keeps everything testable and private. The trade-off is extractive, less fluent output.
- **Explainable algorithms:** closed-form mastery instead of a black box, so the UI can show its inputs.
- **Honest evaluation:** tiny corpus, lexical groundedness, no hosted-model numbers. The README says so.

## Interview questions this prepares you for
RRF vs weighted score fusion · why a fixed 384-d vector column and what a model change costs · how SM-2's ease factor works · Beta posteriors and why recency decay · chunking trade-offs · prompt-injection limits · why sync SQLAlchemy · what the lexical groundedness check misses (paraphrase) · how you'd scale ingestion (Celery, durable queue) · how you'd evaluate at scale (larger corpus, LLM/NLI judge).

## Don't claim
Deployed or in production · hosted OpenAI/Anthropic results · Supabase auth in use · Docker/Celery/CI "verified" · benchmark results beyond the small committed set.
