"""RAG answer verification. The model's output is never trusted: citation ids are checked against what was actually
retrieved, invalid ones are stripped, and each sentence is scored for lexical support by the passage it cites."""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from .retrieval import Hit
from .textutil import lexical_support, split_sentences, tokenize

CITE_RE = re.compile(r"\[(S\d+(?:\s*[,;]\s*S\d+)*)\]")
TRAILING_CITE = re.compile(r"([.!?])[ \t]*((?:\[S\d+(?:\s*[,;]\s*S\d+)*\][ \t]*)+)")
GENERAL_TAG = "(General knowledge)"
SUPPORT_THRESHOLD = 0.3


@dataclass
class SentenceReport:
    text: str
    status: str  # supported | weak | uncited | general | skip
    cites: list[int] = field(default_factory=list)
    support: float | None = None


@dataclass
class Verification:
    text: str
    used: list[int]
    invalid: list[str]
    sentences: list[SentenceReport]
    groundedness: float | None
    has_general_knowledge: bool

    def summary(self) -> dict:
        counts: dict[str, int] = {}
        for s in self.sentences:
            counts[s.status] = counts.get(s.status, 0) + 1
        return {"groundedness": self.groundedness, "counts": counts, "invalid_citations": self.invalid,
                "has_general_knowledge": self.has_general_knowledge,
                "weak_sentences": [s.text[:200] for s in self.sentences if s.status in ("weak", "uncited")][:5]}


def rewrite_query(question: str, history: list[dict]) -> str:
    """Follow-up questions ("why?", "give an example") are retrieved together with the previous user turn."""
    if len(tokenize(question, keep_stopwords=True)) <= 4:
        prev = [m["content"] for m in history if m["role"] == "user"]
        if prev:
            return f"{prev[-1]} {question}"
    return question


def verify_answer(text: str, hits: list[Hit], abstained: bool = False) -> Verification:
    n = len(hits)
    invalid: list[str] = []
    used: set[int] = set()

    def fix(m: re.Match) -> str:
        ids = [int(x[1:]) for x in re.findall(r"S\d+", m.group(1))]
        ok = [i for i in ids if 1 <= i <= n]
        invalid.extend(f"S{i}" for i in ids if not (1 <= i <= n))
        used.update(ok)
        return "".join(f"[S{i}]" for i in ok)

    cleaned = CITE_RE.sub(fix, text)
    cleaned = re.sub(r"[ \t]+([.,;:])", r"\1", re.sub(r"[ \t]{2,}", " ", cleaned))

    if abstained:  # a refusal makes no factual claims, so it is neither grounded nor ungrounded
        return Verification(cleaned, sorted(used), sorted(set(invalid)), [], None, False)
    reports: list[SentenceReport] = []
    in_code = False
    # Models often put the marker after the full stop ("... zero. [S1]"); attach it to the sentence it follows.
    analysis = TRAILING_CITE.sub(lambda m: f" {m.group(2).strip()}{m.group(1)} ", cleaned)
    for line in analysis.split("\n"):
        if line.strip().startswith("```"):
            in_code = not in_code
            continue
        if in_code or not line.strip() or line.strip().startswith(("|", "#", ">")) and "[S" not in line:
            continue
        for sent in split_sentences(line):
            bare = CITE_RE.sub("", sent).strip(" -*_•0123456789.)")
            cites = sorted({int(x) for x in re.findall(r"S(\d+)", " ".join(CITE_RE.findall(sent)))})
            if bare.startswith(GENERAL_TAG):
                reports.append(SentenceReport(sent, "general"))
            elif len(tokenize(bare)) < 3 or bare.endswith("?") or bare.lower().startswith(("check your", "hint", "source")):
                reports.append(SentenceReport(sent, "skip", cites))
            elif cites:
                sup = max(lexical_support(bare, hits[i - 1].text) for i in cites)
                reports.append(SentenceReport(sent, "supported" if sup >= SUPPORT_THRESHOLD else "weak", cites, round(sup, 3)))
            else:
                reports.append(SentenceReport(sent, "uncited"))
    claims = [r for r in reports if r.status in ("supported", "weak", "uncited")]
    grounded = (sum(1 for r in claims if r.status == "supported") / len(claims)) if claims else None
    return Verification(cleaned, sorted(used), sorted(set(invalid)), reports, grounded,
                        any(r.status == "general" for r in reports) or GENERAL_TAG in cleaned)


def citation_payload(hits: list[Hit], used: list[int] | None = None) -> list[dict]:
    out = []
    for i, h in enumerate(hits, 1):
        if used is not None and i not in used:
            continue
        out.append({"tag": f"S{i}", "chunk_id": str(h.chunk_id), "document_id": str(h.document_id),
                    "filename": h.filename, "page": h.page, "page_kind": h.page_kind, "section": h.section,
                    "snippet": h.text[:320], "score": round(h.score, 4), "flagged": h.injection_score >= 0.5})
    return out
