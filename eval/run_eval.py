"""ScholarFlow evaluation harness. Usage (from repo root):

  uv run --project apps/api python eval/run_eval.py --label offline
  LLM_PROVIDER=openai LLM_BASE_URL=... LLM_API_KEY=... EMBEDDING_PROVIDER=openai ... \
      uv run --project apps/api python eval/run_eval.py --label my-model --generate 12

It builds a throw-away user/course in EVAL_DATABASE_URL (default: local scholarflow_eval DB; the schema is DROPPED and
recreated via Alembic), ingests the bundled corpus, then measures retrieval, abstention, ingestion speed and (optionally)
end-to-end tutor quality. Every number in eval/results/*.json was produced by this script; see eval/README.md."""
import argparse
import json
import os
import platform
import statistics
import sys
import tempfile
import time
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent
API = ROOT.parent / "apps/api"
os.environ["DATABASE_URL"] = os.environ.get("EVAL_DATABASE_URL", "postgresql+psycopg://postgres@localhost:5433/scholarflow_eval")
os.environ.setdefault("ENV", "test")
os.environ["STORAGE_DIR"] = tempfile.mkdtemp(prefix="sf-eval-")
os.environ.setdefault("RATE_LIMIT_AI_PER_MIN", "0")
sys.path.insert(0, str(API))

import pymupdf  # noqa: E402
from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from sqlalchemy import select, text  # noqa: E402

from scholarflow.core.config import get_settings  # noqa: E402
from scholarflow.db.models import Chunk, Course, Document, User  # noqa: E402
from scholarflow.db.session import SessionLocal, get_engine  # noqa: E402
from scholarflow.providers.embeddings import get_embedder  # noqa: E402
from scholarflow.services.demo import CORPUS  # noqa: E402
from scholarflow.services.ingestion import process_document  # noqa: E402
from scholarflow.services.retrieval import hybrid_search  # noqa: E402
from scholarflow.services.storage import get_storage  # noqa: E402
from scholarflow.services.tutor import tutor_stream  # noqa: E402

norm = lambda s: " ".join(s.split()).lower()  # noqa: E731


def pctl(xs, p):
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(round(p / 100 * (len(xs) - 1))))] if xs else None


def setup_db():
    eng = get_engine()
    with eng.begin() as c:
        c.execute(text("DROP SCHEMA public CASCADE"))
        c.execute(text("CREATE SCHEMA public"))
    cfg = Config(str(API / "alembic.ini"))
    cfg.set_main_option("script_location", str(API / "migrations"))
    command.upgrade(cfg, "head")


def add_doc(db, user, course, name, data: bytes, ctype):
    import hashlib

    doc_id = uuid.uuid4()
    key = f"{user.id}/{course.id}/{doc_id}/{name}"
    get_storage().put(key, data, ctype)
    db.add(Document(id=doc_id, user_id=user.id, course_id=course.id, filename=name, content_type=ctype, size_bytes=len(data),
                    sha256=hashlib.sha256(data).hexdigest(), storage_key=key))
    db.commit()
    t = time.perf_counter()
    process_document(doc_id)
    wall = (time.perf_counter() - t) * 1000
    d = db.get(Document, doc_id)
    db.refresh(d)
    return d, wall


def ingestion_eval(db, user):
    res = {"documents": []}
    course = Course(user_id=user.id, name="eval")
    db.add(course)
    db.commit()
    for p in sorted(CORPUS.glob("*.md")):
        d, wall = add_doc(db, user, course, p.name, p.read_bytes(), "text/plain")
        assert d.status == "ready", d.error
        res["documents"].append({"file": p.name, "kind": "text", "bytes": d.size_bytes, "units": d.page_count, "chunks": d.chunk_count,
                                 "wall_ms": round(wall, 1), **{k: d.stats[k] for k in ("extract_ms", "chunk_ms", "embed_ms")},
                                 "chunks_per_s": round(d.chunk_count / (wall / 1000), 1)})
    # PDF throughput: the corpus rendered into a PDF with one document per page range
    pdf_course = Course(user_id=user.id, name="eval-pdf")
    db.add(pdf_course)
    db.commit()
    pdf = pymupdf.open()
    for p in sorted(CORPUS.glob("*.md")):
        for _ in range(8):  # repeat to get a ~32-page document so timings are meaningful
            page = pdf.new_page()
            page.insert_textbox(pymupdf.Rect(50, 50, 550, 790), p.read_text()[:3200], fontsize=9)
    d, wall = add_doc(db, user, pdf_course, "corpus.pdf", pdf.tobytes(), "application/pdf")
    assert d.status == "ready", d.error
    res["pdf"] = {"pages": d.page_count, "chunks": d.chunk_count, "bytes": d.size_bytes, "wall_ms": round(wall, 1),
                  "pages_per_s": round(d.page_count / (wall / 1000), 1), **{k: d.stats[k] for k in ("extract_ms", "chunk_ms", "embed_ms")}}
    res["total_chunks_text"] = sum(x["chunks"] for x in res["documents"])
    return course, res


def retrieval_eval(db, user, course, qa):
    chunks = db.scalars(select(Chunk.text).where(Chunk.course_id == course.id)).all()
    ctext = [norm(t) for t in chunks]
    answerable = [q for q in qa if q["answerable"]]
    unans = [q for q in qa if not q["answerable"]]
    coverage = sum(any(norm(q["gold_evidence"]) in c for c in ctext) for q in answerable) / len(answerable)
    out = {"evidence_in_some_chunk": round(coverage, 3), "n_answerable": len(answerable), "n_unanswerable": len(unans), "modes": {}}
    for mode in ("dense", "lexical", "hybrid"):
        ranks, lat = [], []
        for q in answerable:
            t = time.perf_counter()
            r = hybrid_search(db, user_id=user.id, course_id=course.id, query=q["question"], k=6, mode=mode)
            lat.append((time.perf_counter() - t) * 1000)
            rank = next((i + 1 for i, h in enumerate(r.hits) if norm(q["gold_evidence"]) in norm(h.text)), None)
            ranks.append(rank)
        n = len(ranks)
        m = {f"hit@{k}": round(sum(1 for r in ranks if r and r <= k) / n, 3) for k in (1, 3, 6)}
        m["mrr@6"] = round(sum(1 / r for r in ranks if r) / n, 3)
        m["latency_ms_p50"], m["latency_ms_p95"] = round(statistics.median(lat), 1), round(pctl(lat, 95), 1)
        out["modes"][mode] = m
    # abstention gate (hybrid)
    sup_ans = [hybrid_search(db, user_id=user.id, course_id=course.id, query=q["question"]).supported for q in answerable]
    sup_un = [hybrid_search(db, user_id=user.id, course_id=course.id, query=q["question"]).supported for q in unans]
    out["gate"] = {"answerable_supported_rate": round(sum(sup_ans) / len(sup_ans), 3),
                   "unanswerable_correctly_abstained": round(sum(1 for s in sup_un if not s) / len(sup_un), 3)}
    return out


def generation_eval(db, user, course, qa, n):
    answerable = [q for q in qa if q["answerable"]][:n]
    unans = [q for q in qa if not q["answerable"]][: max(2, n // 4)]
    rows = []
    for q in answerable + unans:
        t = time.perf_counter()
        done = None
        for ev in tutor_stream(db, user_id=user.id, course=course, question=q["question"], mode="direct", conversation_id=None, document_ids=None):
            if ev["event"] == "done":
                done = ev["data"]
        if done is None:
            rows.append({"id": q["id"], "error": True})
            continue
        cites = done["citations"]
        chunk_texts = {c["chunk_id"]: db.get(Chunk, uuid.UUID(c["chunk_id"])).text for c in cites}
        row = {"id": q["id"], "answerable": q["answerable"], "n_citations": len(cites), "wall_s": round(time.perf_counter() - t, 2),
               "ttft_ms": done["meta"].get("first_token_ms"), "in_tok": done["meta"]["input_tokens"], "out_tok": done["meta"]["output_tokens"],
               "groundedness": done["grounding"].get("groundedness"), "supported": done["meta"]["supported"]}
        if q["answerable"]:
            good = [c for c in cites if norm(q["gold_evidence"]) in norm(chunk_texts[c["chunk_id"]])]
            row["citation_precision"] = round(len(good) / len(cites), 3) if cites else None
            row["gold_cited"] = bool(good)
        else:
            row["abstained"] = (not done["meta"]["supported"]) and not cites
        rows.append(row)
    ok = [r for r in rows if not r.get("error")]
    a = [r for r in ok if r["answerable"]]
    u = [r for r in ok if not r["answerable"]]
    g = [r["groundedness"] for r in a if r["groundedness"] is not None]
    cp = [r["citation_precision"] for r in a if r.get("citation_precision") is not None]
    return {"n_answerable": len(a), "n_unanswerable": len(u), "errors": len(rows) - len(ok),
            "gold_passage_cited_rate": round(sum(r["gold_cited"] for r in a) / len(a), 3) if a else None,
            "citation_precision_mean": round(statistics.mean(cp), 3) if cp else None,
            "answers_with_no_citation": sum(1 for r in a if r["n_citations"] == 0),
            "groundedness_mean": round(statistics.mean(g), 3) if g else None,
            "unanswerable_abstained_rate": round(sum(r["abstained"] for r in u) / len(u), 3) if u else None,
            "latency_s_p50": round(statistics.median(r["wall_s"] for r in ok), 2) if ok else None,
            "latency_s_p95": pctl([r["wall_s"] for r in ok], 95),
            "ttft_ms_p50": round(statistics.median([r["ttft_ms"] for r in ok if r["ttft_ms"]]), 1) if any(r["ttft_ms"] for r in ok) else None,
            "tokens_in_total": sum(r["in_tok"] for r in ok), "tokens_out_total": sum(r["out_tok"] for r in ok),
            "tokens_per_answer_mean": round(statistics.mean(r["in_tok"] + r["out_tok"] for r in ok), 1) if ok else None,
            "per_question": rows}


def markdown(r):
    s = r["config"]
    L = [f"# Eval results: {r['label']}", "", f"- generator: `{s['generator']}`, embedder: `{s['embedder']}`, python {s['python']}, {s['platform']}",
         f"- dataset: {r['retrieval']['n_answerable']} answerable + {r['retrieval']['n_unanswerable']} unanswerable questions over {r['ingestion']['total_chunks_text']} chunks",
         f"- chunk sanity: gold evidence appears verbatim in some chunk for {r['retrieval']['evidence_in_some_chunk']:.0%} of questions", "",
         "## Retrieval (k=6)", "", "| mode | hit@1 | hit@3 | hit@6 | MRR@6 | p50 ms | p95 ms |", "|---|---|---|---|---|---|---|"]
    for m, v in r["retrieval"]["modes"].items():
        L.append(f"| {m} | {v['hit@1']} | {v['hit@3']} | {v['hit@6']} | {v['mrr@6']} | {v['latency_ms_p50']} | {v['latency_ms_p95']} |")
    g = r["retrieval"]["gate"]
    L += ["", f"Abstention gate: answerable questions judged supported **{g['answerable_supported_rate']}**; unanswerable correctly abstained **{g['unanswerable_correctly_abstained']}**.", "",
          "## Ingestion", "", "| file | bytes | units | chunks | wall ms | extract | chunk | embed | chunks/s |", "|---|---|---|---|---|---|---|---|---|"]
    for d in r["ingestion"]["documents"]:
        L.append(f"| {d['file']} | {d['bytes']} | {d['units']} | {d['chunks']} | {d['wall_ms']} | {d['extract_ms']} | {d['chunk_ms']} | {d['embed_ms']} | {d['chunks_per_s']} |")
    p = r["ingestion"]["pdf"]
    L.append(f"\nPDF: {p['pages']} pages, {p['chunks']} chunks in {p['wall_ms']} ms ({p['pages_per_s']} pages/s; extract {p['extract_ms']} ms, embed {p['embed_ms']} ms).")
    if r.get("generation"):
        x = r["generation"]
        L += ["", "## End-to-end tutor (mode=direct)", "", f"- answerable: {x['n_answerable']}, unanswerable: {x['n_unanswerable']}, errors: {x['errors']}",
              f"- gold passage cited: {x['gold_passage_cited_rate']}; citation precision (mean): {x['citation_precision_mean']}; answers with no citation: {x['answers_with_no_citation']}",
              f"- groundedness (lexical-support, mean): {x['groundedness_mean']}; unanswerable abstained/declined without citations: {x['unanswerable_abstained_rate']}",
              f"- latency p50/p95: {x['latency_s_p50']}s / {x['latency_s_p95']}s; time-to-first-token p50: {x['ttft_ms_p50']} ms",
              f"- tokens: {x['tokens_in_total']} in / {x['tokens_out_total']} out (mean {x['tokens_per_answer_mean']} per answer; 0 for the offline generator, which uses no model)"]
    L += ["", "_Generated by eval/run_eval.py; see eval/README.md for methodology and caveats._"]
    return "\n".join(L) + "\n"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--label", default="run")
    ap.add_argument("--generate", type=int, default=0, help="number of answerable questions to run end-to-end (0 = skip)")
    a = ap.parse_args()
    qa = [json.loads(line) for line in (ROOT / "data/qa.jsonl").read_text().splitlines() if line.strip()]
    setup_db()
    s = get_settings()
    db = SessionLocal()
    user = User(email="eval@example.com")
    db.add(user)
    db.commit()
    course, ing = ingestion_eval(db, user)
    from scholarflow.services.generation import get_generator

    res = {"label": a.label, "config": {"generator": get_generator().name, "embedder": get_embedder().name, "llm_provider": s.llm_provider,
                                          "chunk_target_tokens": s.chunk_target_tokens, "python": platform.python_version(), "platform": platform.platform()},
           "ingestion": ing, "retrieval": retrieval_eval(db, user, course, qa)}
    if a.generate:
        res["generation"] = generation_eval(db, user, course, qa, a.generate)
    out = ROOT / "results"
    out.mkdir(exist_ok=True)
    (out / f"{a.label}.json").write_text(json.dumps(res, indent=2))
    (out / f"{a.label}.md").write_text(markdown(res))
    print(markdown(res))


if __name__ == "__main__":
    main()
