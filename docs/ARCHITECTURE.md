# ScholarFlow architecture

## 1. Overview
Monorepo: `apps/api` (FastAPI, SQLAlchemy, Alembic, Celery), `apps/web` (React/Vite/Tailwind), `eval/` (evaluation harness), `docs/`.

```mermaid
flowchart LR
  subgraph Browser
    UI[React app<br/>TanStack Query · Zustand · React Flow · Recharts]
  end
  UI -- "REST + SSE (Bearer JWT)" --> API[FastAPI]
  API --> PG[(PostgreSQL + pgvector)]
  API -- enqueue --> R[(Redis)]
  R --> W[Celery worker<br/>document processing]
  W --> PG
  API --> ST[(Storage<br/>local disk / Supabase)]
  W --> ST
  API -- "chat + embeddings (httpx, retries)" --> LLM[OpenAI-compatible / Anthropic / Ollama]
  UI -. "sign-in (Supabase mode)" .-> SB[Supabase Auth]
  API -. "verify JWT (JWKS / HS256)" .-> SB
```

## 2. Repository structure
```
apps/api/scholarflow/
  core/        config (env), structured logging, typed errors, JWT/password security, rate limiter
  db/          SQLAlchemy models + session;  migrations/ (Alembic, incl. pgvector, HNSW + GIN indexes)
  providers/   llm.py (OpenAI-compatible + Anthropic clients), embeddings.py (hashing + OpenAI-compatible)
  services/    extraction, chunking, ingestion, retrieval, rag (verification), generation (LLM | heuristic), structured,
               sm2, mastery, planner (pure algorithms), flashcards, exams, graph, learning (aggregates), demo, tutor
  routers/     auth, courses (+documents, search, chunks), tutor (SSE), study (flashcards, exams), insights
  workers/     celery_app.py
apps/web/src/  api/ (generated types + hooks) · components/ui (design system) · features/<screen> · stores · lib
```

## 3. Database schema
`users` 1—* `courses` 1—* `documents` 1—* `chunks` (text, page, section, `embedding vector(384)` HNSW cosine, generated `tsv` GIN).
`courses` 1—* `concepts` (unique per normalised name) with `concept_sources` (concept↔chunk) and `concept_edges`.
`courses` 1—* `conversations` 1—* `messages` (citations + grounding report as JSONB).
`flashcards` (SM-2 state: ease, interval, repetitions, lapses, due_at) 1—* `review_logs`.
`exams` 1—* `exam_questions` (answer key stored server-side) 1—1 `exam_answers`.
`study_plans` 1—* `study_sessions`. **Every user-owned table has `user_id` and every query filters on it.** Deleting a course cascades.

## 4. API
All routes are under `/api`; errors use one envelope `{"error":{"code","message","details"}}`. Types for the frontend are generated from
`/openapi.json` (`npm run gen:api`). Interactive docs at `/docs` outside production.

| Method | Path | Summary |
|---|---|---|
| GET | `/api/analytics/overview` | Overview |
| POST | `/api/auth/login` | Login |
| GET | `/api/auth/me` | Me |
| POST | `/api/auth/register` | Register |
| GET | `/api/chunks/{chunk_id}` | Get Chunk |
| GET | `/api/concepts/{concept_id}` | Concept Detail |
| GET | `/api/config` | Public Config |
| GET | `/api/conversations/{conversation_id}` | Get Conversation |
| DELETE | `/api/conversations/{conversation_id}` | Delete Conversation |
| GET | `/api/courses` | List Courses |
| POST | `/api/courses` | Create Course |
| GET | `/api/courses/{course_id}` | Get Course |
| PATCH | `/api/courses/{course_id}` | Patch Course |
| DELETE | `/api/courses/{course_id}` | Delete Course |
| GET | `/api/courses/{course_id}/analytics` | Course Analytics |
| GET | `/api/courses/{course_id}/conversations` | List Conversations |
| GET | `/api/courses/{course_id}/documents` | List Documents |
| POST | `/api/courses/{course_id}/documents` | Upload Document |
| GET | `/api/courses/{course_id}/exams` | List Exams |
| POST | `/api/courses/{course_id}/exams/generate` | Gen Exam |
| GET | `/api/courses/{course_id}/flashcards` | List Cards |
| POST | `/api/courses/{course_id}/flashcards` | Create Card |
| POST | `/api/courses/{course_id}/flashcards/generate` | Gen Cards |
| GET | `/api/courses/{course_id}/flashcards/queue` | Queue |
| GET | `/api/courses/{course_id}/flashcards/stats` | Card Stats |
| GET | `/api/courses/{course_id}/graph` | Graph |
| POST | `/api/courses/{course_id}/graph/build` | Graph Build |
| GET | `/api/courses/{course_id}/mastery` | Mastery |
| POST | `/api/courses/{course_id}/plans` | Create Plan |
| GET | `/api/courses/{course_id}/plans/current` | Current Plan |
| GET | `/api/courses/{course_id}/recommendations` | Recs |
| POST | `/api/courses/{course_id}/search` | Search |
| POST | `/api/courses/{course_id}/tutor/stream` | Stream |
| POST | `/api/demo/seed` | Demo Seed |
| GET | `/api/documents/{document_id}` | Get Document |
| DELETE | `/api/documents/{document_id}` | Delete Document |
| POST | `/api/documents/{document_id}/reprocess` | Reprocess Document |
| GET | `/api/exams/{exam_id}` | Get Exam |
| DELETE | `/api/exams/{exam_id}` | Delete Exam |
| POST | `/api/exams/{exam_id}/start` | Start Exam |
| POST | `/api/exams/{exam_id}/submit` | Submit Exam |
| PATCH | `/api/flashcards/{card_id}` | Patch Card |
| DELETE | `/api/flashcards/{card_id}` | Delete Card |
| POST | `/api/flashcards/{card_id}/review` | Review Card |
| DELETE | `/api/plans/{plan_id}` | Delete Plan |
| PATCH | `/api/sessions/{session_id}` | Patch Session |
| GET | `/health` | Health |

## 5. RAG implementation
1. **Ingest** (worker): validate type by magic bytes → extract (PyMuPDF blocks, sorted) → clean (dehyphenate, reflow, drop page numbers and repeated headers/footers, strip zero-width/control chars) → **structure-aware chunking** (sentences packed to ~220 tokens, max 320, 40-token overlap, never crossing pages, new chunk at each heading) → embed in batches → store. Progress/stage/error are written to `documents` and polled by the UI.
2. **Retrieve** (`services/retrieval.py`): top-30 by pgvector cosine **and** top-30 by Postgres full-text (`ts_rank_cd`, OR-query) over `section + text`; fuse with **Reciprocal Rank Fusion** `score(d)=Σ 1/(60+rank_r(d))`; keep top-6. Follow-up questions are retrieved with the previous user turn appended.
3. **Support gate**: answer only if ≥50% of the question's content stems occur in a retrieved chunk, or best cosine ≥ 0.35 (or ≥0.2 with ≥34% coverage). Otherwise the tutor says the materials don't cover it.
4. **Generate**: system rules + sources wrapped as `<source id="S1" document=… page=…>`; document text is neutralised (it cannot close our tags), flagged if it looks like instructions, and the model is told it is data. Streamed over SSE.
5. **Verify** (`services/rag.py`, never trusts the model): citation ids not in the retrieved set are stripped and reported; each factual sentence is scored for lexical support by the passage it cites (stem overlap ≥ 0.30 → *supported*, else *weak*; none → *uncited*; `(General knowledge)` → *general*). The UI shows the groundedness %, unverified-claim count, and lets users open the exact stored passage (`GET /api/chunks/{id}`).

## 6. Algorithms
- **SM-2**: `EF' = max(1.3, EF + 0.1 − (5−q)(0.08 + (5−q)0.02))`; q<3 ⇒ repetitions=0, interval=1; else interval = 1, 6, then `round(I·EF)`. Buttons map Again/Hard/Good/Easy → q = 1/3/4/5. *Retention* = recall success on reviews of cards already learned (previous interval ≥ 1 day).
- **Mastery** (`services/mastery.py`): evidence outcome `s∈[0,1]` (exam score fraction, or flashcard quality → {0,0,.25,.6,.85,1}); weight `w = 0.5^(age/21d) · source(exam 1.0, card 0.6) · difficulty(0.8/1/1.25)`. Beta(1,1) prior: `α=1+Σ w s, β=1+Σ w(1−s)`; mastery=α/(α+β); confidence=n_eff/(n_eff+4); pessimistic bound = mean − sd. Status: unassessed (n_eff<0.5), weak (<0.6), developing (<0.8), strong. The UI shows the formula inputs for each topic.
- **Adaptive difficulty**: mastery <0.45 ⇒ easy, <0.75 ⇒ medium, else hard (per topic, used by "adaptive" exams and topic practice).
- **Planner** (`services/planner.py`): slots per day = ⌊minutes/session⌋; last day = review of weakest topics; day before = timed mock exam (horizon ≥4 days); topic weight `(0.3+0.7·importance)(1.1−mastery)(1+0.5·min(due,8)/8)`; sessions allocated proportionally then **interleaved by stride scheduling** (virtual time (j+½)/slots).
- **Knowledge graph**: LLM mode extracts concepts/relations as schema-validated JSON (batches, merged by normalised name, relations to unknown concepts dropped). Offline mode: RAKE-style candidates scored by TF-IDF, subsumption pruning, co-occurrence relations `co/√(df_a·df_b)`.
- **Structured output**: every AI-generated artifact is validated with Pydantic; invalid items are dropped individually; unusable output triggers one repair retry with the validation error; shortfalls are topped up (≤2 extra calls).

## 7. Authentication flow
- **Supabase mode** (`AUTH_MODE=supabase`): browser signs in with supabase-js (public URL + anon key from `GET /api/config`) → sends the access token as `Authorization: Bearer` → API verifies the signature (HS256 secret, or asymmetric keys via the project's JWKS), audience `authenticated`, expiry → provisions a `users` row on first sight (id = JWT `sub`). The service-role key is only ever used server-side (Storage).
- **Local mode** (dev/demo): `/auth/register|login` with scrypt-hashed passwords, HS256 tokens signed with `JWT_SECRET`. Production start-up **refuses** a default secret or local auth.
- Authorization: `owned()` loads rows by `id AND user_id`; other users' ids return 404. Covered by isolation tests.
- Trade-off: the token lives in `localStorage` (simple, XSS-exposed). Markdown rendering disables raw HTML and there is no `dangerouslySetInnerHTML`. A cookie-based session is the stronger option for a hardened deployment.

## 8. Local development
See the root README. Postgres needs the `vector` extension (`pgvector/pgvector` image, or `brew install pgvector`). Switching embedding model/dimension requires `EMBEDDING_DIM` to match the `chunks.embedding` column and re-processing documents (`POST /documents/{id}/reprocess`).

## 9. Deployment
- `docker-compose.yml` runs db (pgvector), redis, api, celery worker, web (nginx proxying `/api`). **Not executed in development (no Docker on the dev machine); review before use.**
- Set: `ENV=prod`, a long `JWT_SECRET` (or Supabase vars), `CORS_ORIGINS`, `LLM_*`, `EMBEDDING_*`, `TASK_MODE=celery`, `REDIS_URL`, `STORAGE_BACKEND=supabase` for shared storage between api and worker. The API refuses to start in prod with insecure settings. Run `alembic upgrade head` on deploy (the API image does so).
- The API is stateless apart from Postgres/Redis/storage, so it scales horizontally; rate limits are shared through Redis.

## 10. Testing strategy
- **Unit (pytest)**: SM-2, mastery, planner, chunking, cleaning, verification, text utils — including hand-computed expectations.
- **API integration (pytest, real Postgres+pgvector, schema built by Alembic)**: auth, isolation, uploads, ingestion, retrieval, SSE tutor, LLM path via scripted fake LLM (prompt contents asserted), provider clients via mocked HTTP.
- **Frontend (vitest)**: SSE parser. **E2E (Playwright, real API + UI)**: login guard, upload→index→search→cited answer→citation dialog, invalid upload, flashcard+exam+mastery+analytics, graph, theme.
- **Evaluation**: `eval/` (retrieval, citations, groundedness, latency, tokens, ingestion). CI runs lint, mypy, pytest, tsc, eslint, vitest, build and Playwright.

## 8b. Trade-offs
- *Hashing embedder as default*: runs anywhere and is deterministic, but is lexical only. Production should use a real embedding model (the committed eval run used `all-minilm`).
- *Lexical groundedness check* is cheap and deterministic but misses paraphrase; an LLM/NLI judge would be more accurate and more costly.
- *Sync SQLAlchemy + threadpool* keeps Celery/FastAPI code shared and simple at the cost of peak concurrency.
- *Fixed vector dimension* (384) keeps the index fast but ties deployments to a model dimension.
- *Concepts = topics*: one graph drives flashcards, exams, mastery and planning, but quality depends on extraction quality (weak with the offline extractor).
- *Prompt-injection*: mitigations (delimiting, neutralising tags, flagging, no tools, output verification) reduce but do not eliminate risk.
