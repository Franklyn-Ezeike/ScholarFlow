"""Offline, deterministic generators (no LLM): keyphrase/concept extraction, cloze flashcards, question synthesis,
extractive answering and lexical grading. These are real algorithms, but they are *not* generative AI: output quality is
bounded by the source text's wording. They power demo mode, tests and the evaluation suite without credentials."""
from __future__ import annotations

import hashlib
import math
import random
import re
from collections import Counter, defaultdict
from dataclasses import dataclass
from typing import Protocol

from .drafts import (
    CardDraft,
    ConceptDraft,
    ConceptGraphDraft,
    GradeResult,
    QuestionDraft,
    RelationDraft,
)
from .textutil import STOPWORDS, split_sentences, stem, stems, tokenize


class PassageLike(Protocol):
    text: str
    section: str | None


_WORD_RE = re.compile(r"[A-Za-z][A-Za-z0-9'\-]*")
_DEF_RE = re.compile(r"\b(is|are|refers? to|is defined as|means|denotes|describes)\b", re.I)


def _segments(text: str) -> list[list[str]]:
    """Split text into runs of consecutive non-stopword words (RAKE-style candidate segments)."""
    segs: list[list[str]] = []
    cur: list[str] = []
    for m in re.finditer(r"[A-Za-z][A-Za-z0-9'\-]*|[.,;:!?()\[\]{}\"“”]", text):
        tok = m.group(0)
        if not tok[0].isalpha() or tok.lower() in STOPWORDS or len(tok) < 2:
            if cur:
                segs.append(cur)
            cur = []
        else:
            cur.append(tok)
    if cur:
        segs.append(cur)
    return segs


def _ngrams(seg: list[str], max_n: int = 3):
    for n in range(1, min(max_n, len(seg)) + 1):
        for i in range(len(seg) - n + 1):
            yield seg[i : i + n]


def _key(words: list[str]) -> str:
    return " ".join(stem(w.lower()) for w in words)


def best_definition_sentence(text_chunks: list[str], surface: str) -> str:
    cands: list[tuple[float, str]] = []
    pat = re.compile(re.escape(surface), re.I)
    for t in text_chunks:
        for s in split_sentences(t):
            if pat.search(s) and 30 <= len(s) <= 320:
                score = (2.0 if _DEF_RE.search(s) else 0.0) + (1.0 if pat.match(s) or s.lower().startswith(surface.lower()) else 0)
                score -= abs(len(s) - 140) / 400
                cands.append((score, s))
    return max(cands, default=(0, ""))[1]


def extract_concepts(passages: list[PassageLike], max_concepts: int | None = None) -> ConceptGraphDraft:
    n = len(passages)
    if n == 0:
        return ConceptGraphDraft(concepts=[])
    k = max_concepts or min(40, max(8, n // 2 + 6))
    tf: dict[str, Counter[int]] = defaultdict(Counter)
    surface: dict[str, Counter[str]] = defaultdict(Counter)
    for i, p in enumerate(passages):
        for seg in _segments(p.text):
            for gram in _ngrams(seg):
                if len(gram) == 1 and len(gram[0]) < 4:
                    continue
                if any(w.isdigit() for w in gram):
                    continue
                key = _key(gram)
                tf[key][i] += 1
                surface[key][" ".join(gram)] += 1
    headings = " ".join((p.section or "").lower() for p in passages)
    heading_stems = set(stems(headings))

    def score(key: str) -> float:
        df = len(tf[key])
        idf = math.log(1 + n / df)
        words = key.split()
        s = sum(1 + math.log(c) for c in tf[key].values()) * idf * (1 + 0.6 * (len(words) - 1))
        if all(w in heading_stems for w in words):
            s *= 1.5
        return s

    min_df = 2 if n >= 4 else 1
    cands = [k_ for k_ in tf if len(tf[k_]) >= min_df and not all(w in STOPWORDS for w in k_.split())]
    if len(cands) < 5:
        cands = list(tf)
    ranked = sorted(cands, key=lambda c: (-score(c), c))
    chosen: list[str] = []
    for c in ranked:
        if len(chosen) >= k:
            break
        words = c.split()
        # subsumption: drop a sub-phrase if a chosen longer phrase contains it and covers ~as many chunks
        if any(len(o.split()) > len(words) and c in o and len(tf[o]) >= 0.7 * len(tf[c]) for o in chosen):
            continue
        # a longer phrase displaces already-chosen sub-phrases it contains with similar coverage
        chosen = [o for o in chosen if not (len(o.split()) < len(words) and o in c and len(tf[c]) >= 0.7 * len(tf[o]))]
        chosen.append(c)
    chosen = chosen[:k]
    if not chosen:
        return ConceptGraphDraft(concepts=[])
    max_s = max(score(c) for c in chosen)

    def display(key: str) -> str:
        best = surface[key].most_common(1)[0][0]
        return best if any(ch.isupper() for ch in best[1:]) else (best[0].upper() + best[1:] if len(best.split()) > 1 else best.capitalize() if best.islower() else best)

    concepts: list[ConceptDraft] = []
    names: dict[str, str] = {}
    for c in chosen:
        name = display(c)
        idxs = [i for i, _ in tf[c].most_common(5)]
        desc = best_definition_sentence([passages[i].text for i in idxs], surface[c].most_common(1)[0][0])
        concepts.append(ConceptDraft(name=name, description=desc, importance=round(score(c) / max_s, 3),
                                     sources=[i + 1 for i in idxs]))
        names[c] = name
    # relations: co-occurrence strength = co / sqrt(df_a * df_b)
    rels: dict[tuple[str, str], float] = {}
    for a_i, a in enumerate(chosen):
        for b in chosen[a_i + 1 :]:
            co = len(set(tf[a]) & set(tf[b]))
            if co:
                rels[(a, b)] = co / math.sqrt(len(tf[a]) * len(tf[b]))
    per_node: dict[str, list[tuple[float, str, str]]] = defaultdict(list)
    for (a, b), w in rels.items():
        if w >= 0.12:
            per_node[a].append((w, a, b))
            per_node[b].append((w, a, b))
    keep: set[tuple[str, str]] = set()
    for lst in per_node.values():
        for _, a, b in sorted(lst, reverse=True)[:3]:
            keep.add((a, b))
    desc_by_key = {c: concepts[i].description.lower() for i, c in enumerate(chosen)}
    relations = []
    for a, b in sorted(keep):
        if b.split()[0] in desc_by_key[a] and all(w in desc_by_key[a] for w in b.split()[:1]):
            relations.append(RelationDraft(source=names[a], target=names[b], relation="involves"))
        elif a.split()[0] in desc_by_key[b]:
            relations.append(RelationDraft(source=names[b], target=names[a], relation="involves"))
        else:
            relations.append(RelationDraft(source=names[a], target=names[b], relation="related to"))
    return ConceptGraphDraft(concepts=concepts, relations=relations)


# ------------------------------------------------------------------ flashcards / questions
def _blank(sentence: str, term: str) -> str | None:
    new, n = re.subn(re.escape(term), "_____", sentence, count=1, flags=re.I)
    return new if n else None


def make_cards(concepts: list[ConceptDraft], passages: list[PassageLike], limit: int) -> list[CardDraft]:
    cards: list[CardDraft] = []
    for c in sorted(concepts, key=lambda c: -c.importance):
        if len(cards) >= limit:
            break
        s = c.description.strip()
        if not s:
            continue
        src = c.sources[0] if c.sources else None
        if _DEF_RE.search(s) and s.lower().find(c.name.lower()) <= 20:
            cards.append(CardDraft(front=f"Define: {c.name}", back=s, concept=c.name, source=src))
        else:
            blanked = _blank(s, c.name)
            if blanked:
                cards.append(CardDraft(front=f"Fill in the blank: {blanked}", back=c.name, concept=c.name, source=src))
            else:
                cards.append(CardDraft(front=f"What do the course materials say about {c.name}?", back=s,
                                       concept=c.name, source=src))
    return cards


def _rng(seed: str) -> random.Random:
    return random.Random(int(hashlib.sha256(seed.encode()).hexdigest()[:12], 16))


def make_questions(concepts: list[ConceptDraft], *, count: int, types: list[str],
                   difficulty_for: dict[str, str], neighbors: dict[str, list[str]]) -> list[QuestionDraft]:
    usable = [c for c in concepts if c.description]
    if not usable:
        return []
    out: list[QuestionDraft] = []
    names = [c.name for c in concepts]
    i = 0
    while len(out) < count and i < count * 6:
        c = usable[i % len(usable)]
        qtype = types[(i // 1) % len(types)] if types else "mcq"
        i += 1
        diff = difficulty_for.get(c.name, "medium")
        rng = _rng(f"{c.name}|{qtype}|{i}")
        sent = c.description
        src = c.sources[0] if c.sources else None
        pool = [n for n in (neighbors.get(c.name, []) if diff != "easy" else []) if n != c.name]
        pool += [n for n in names if n != c.name and n not in pool]
        if qtype == "mcq":
            blanked = _blank(sent, c.name)
            if not blanked or len(pool) < 3:
                continue
            opts = [c.name, *pool[:3]]
            rng.shuffle(opts)
            out.append(QuestionDraft(qtype="mcq", prompt=f"Which term best completes the statement? {blanked}",
                                     options=opts, answer=str(opts.index(c.name)), difficulty=diff,
                                     explanation=f"From the course materials: {sent}", concept=c.name, source=src))
        elif qtype == "tf":
            if not pool or c.name.lower() not in sent.lower():
                continue
            make_true = rng.random() < 0.5
            stmt = sent if make_true else re.sub(re.escape(c.name), pool[0], sent, count=1, flags=re.I)
            out.append(QuestionDraft(qtype="tf", prompt=f"True or false: {stmt}", answer="true" if make_true else "false",
                                     difficulty=diff, concept=c.name, source=src,
                                     explanation=f"The source states: {sent}"))
        else:
            out.append(QuestionDraft(qtype="short", prompt=f"In your own words, explain: {c.name}", answer=sent,
                                     difficulty=diff, concept=c.name, source=src,
                                     explanation="Key points are taken from the source passage."))
    # dedupe by prompt
    seen, uniq = set(), []
    for q in out:
        if q.prompt not in seen:
            seen.add(q.prompt)
            uniq.append(q)
    return uniq[:count]


def grade_short(response: str, reference: str) -> GradeResult:
    """Lexical key-term coverage. score = min(1, coverage / 0.7) where coverage = |ref ∩ resp| / |ref| over stems."""
    ref = [s for s in dict.fromkeys(stems(reference))]
    resp = set(stems(response))
    if not ref:
        return GradeResult(score=0.0, feedback="No reference answer available.", missing=[])
    hit = [s for s in ref if s in resp]
    coverage = len(hit) / len(ref)
    score = min(1.0, coverage / 0.7) if len(resp) >= 3 else 0.0
    missing_terms = [w for w in tokenize(reference) if stem(w) not in resp]
    missing = list(dict.fromkeys(missing_terms))[:6]
    fb = (f"Covered {len(hit)}/{len(ref)} key terms from the reference answer (lexical match, not semantic grading)."
          + (f" Consider mentioning: {', '.join(missing)}." if missing and score < 1 else ""))
    return GradeResult(score=round(score, 3), feedback=fb, missing=missing)


# ------------------------------------------------------------------ extractive answering
@dataclass
class Scored:
    tag: int
    sentence: str
    score: float


def rank_sentences(question: str, passages: list[tuple[int, str]], top: int = 3) -> list[Scored]:
    q = set(stems(question))
    q_bi = {f"{a}_{b}" for a, b in zip(stems(question), stems(question)[1:], strict=False)}
    scored: list[Scored] = []
    for tag, text in passages:
        for s in split_sentences(text):
            if len(s) < 25:
                continue
            st = stems(s)
            if not st:
                continue
            overlap = len(q & set(st)) / max(1, len(q))
            bi = {f"{a}_{b}" for a, b in zip(st, st[1:], strict=False)}
            bonus = 0.3 * len(q_bi & bi)
            scored.append(Scored(tag, s, overlap + bonus - min(0.15, max(0, len(s) - 300) / 2000)))
    chosen = sorted(scored, key=lambda x: -x.score)[:top]
    return [c for c in chosen if c.score > 0]
