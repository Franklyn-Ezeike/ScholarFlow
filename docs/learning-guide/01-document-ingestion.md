# Document ingestion
**Files:** `routers/courses.py` (upload), `services/extraction.py`, `chunking.py`, `ingestion.py`, `tasks.py`, `workers/celery_app.py`.

**What happens.** `POST /courses/{id}/documents` reads the upload in 1 MB pieces (so oversized files are rejected early), checks the file's *content* (PDF magic bytes) against its extension, hashes it (duplicates → 409), stores it, creates a `documents` row with status `queued`, and hands the id to a background task. The worker extracts text, cleans it, chunks it, embeds each batch and writes `chunks`, updating `stage`/`progress` as it goes so the UI can show a progress bar. Failures are caught and stored as a user-readable `error` (e.g. scanned PDFs without text → "needs OCR").

**Why chunks?** A model can't read a whole textbook per question and a vector for a whole document is too vague. We cut text into ~220-token pieces on sentence boundaries, never across pages (so "page 7" is always true), and start a new chunk at every heading. A little overlap keeps ideas that straddle a boundary findable.

**Why a queue?** Embedding is slow and must not block web requests. With `TASK_MODE=celery` a separate worker does it; in dev a thread does.

**Try it:** upload a text file and watch `GET /documents/{id}` change; read `chunks` in psql.
