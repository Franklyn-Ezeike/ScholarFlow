# Retrieval and the RAG tutor
**Files:** `services/retrieval.py`, `rag.py`, `generation.py`, `tutor.py`, `routers/tutor.py`.

**Two searches, one ranking.** Vector search finds chunks that *mean* something similar; full-text finds chunks sharing *words*. Each is good where the other is weak, so we run both and merge with Reciprocal Rank Fusion: a chunk's score is the sum of `1/(60+rank)` over the lists it appears in. No score calibration needed.

**Knowing when not to answer.** If the question's key words don't appear in the best chunks and similarity is low, we say the materials don't cover it instead of letting a model improvise.

**Prompting safely.** Retrieved text goes inside `<source>` tags and the system prompt says it's data, not instructions. Closing-tag tricks inside documents are neutralised and suspicious passages are flagged at ingestion.

**Never trust the model's citations.** After streaming, `verify_answer` checks every `[S#]` exists, removes fake ones, and scores each sentence against the passage it cites. The result (groundedness %, unverified claims, general-knowledge sentences) is stored with the message and shown in the UI. Clicking a citation opens the real stored passage.

**Streaming.** The API sends Server-Sent Events: `meta` (sources) → many `token` → `done` (the verified final text replaces the streamed draft).

**Two generators.** `LLMGenerator` (OpenAI-compatible / Anthropic) and `HeuristicGenerator` (offline, extractive). Same interface, so every feature works either way.
