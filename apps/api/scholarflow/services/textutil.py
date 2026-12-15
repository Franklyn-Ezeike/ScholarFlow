"""Small, dependency-free text utilities shared by chunking, retrieval, grading and heuristics."""
from __future__ import annotations

import math
import re
import unicodedata

STOPWORDS = frozenset("""a about above after again against all am an and any are aren't as at be because been before being below
between both but by can can't cannot could couldn't did didn't do does doesn't doing don't down during each few for from further had
hadn't has hasn't have haven't having he her here hers herself him himself his how i if in into is isn't it its itself just let's me
more most mustn't my myself no nor not of off on once only or other ought our ours ourselves out over own same shan't she should
shouldn't so some such than that the their theirs them themselves then there these they this those through to too under until up
very was wasn't we were weren't what when where which while who whom why will with won't would wouldn't you your yours yourself
yourselves also may might much many one two three use used using like us via per etc eg ie s t d ll re ve m
explain describe define tell give show please question answer difference between how does what is are
""".split())

_WORD = re.compile(r"[a-z0-9]+(?:'[a-z]+)?")  # hyphenated compounds split into their parts: "bias-variance" -> bias, variance
_ZERO_WIDTH = dict.fromkeys(map(ord, "​‌‍⁠﻿‪‫‬‭‮⁦⁧⁨⁩"))
_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def estimate_tokens(text: str) -> int:
    """Cheap token estimate (~4 chars/token for English). Used for chunk sizing, not billing."""
    return max(1, math.ceil(len(text) / 4))


def stem(w: str) -> str:
    """Very light suffix stripper (not Porter): plural -> derivational suffixes. Enough to match inflected forms."""
    if len(w) <= 3:
        return w
    if w.endswith("ies") and len(w) > 4:
        w = w[:-3] + "y"
    elif w.endswith("sses"):
        w = w[:-2]
    elif w.endswith("s") and not w.endswith(("ss", "us", "is")):
        w = w[:-1]
    for suf in ("ization", "ation", "ized", "izing", "ize", "ingly", "ment", "ness", "ity", "ing", "ied", "ers", "er", "ed", "es", "ly"):
        if w.endswith(suf) and len(w) - len(suf) >= 3:
            base = w[: -len(suf)]
            return base + "y" if suf == "ied" else base
    return w


def tokenize(text: str, *, keep_stopwords: bool = False) -> list[str]:
    toks = _WORD.findall(text.lower().replace("’", "'"))
    return toks if keep_stopwords else [t for t in toks if t not in STOPWORDS]


def stems(text: str) -> list[str]:
    return [stem(t) for t in tokenize(text)]


_SENT_SPLIT = re.compile(r"(?<=[.!?])[\"')\]]*\s+(?=[A-Z0-9\"'(\[])|\n{2,}")
_ABBREV = ("e.g.", "i.e.", "etc.", "fig.", "eq.", "vs.", "dr.", "mr.", "mrs.", "no.", "cf.")


def split_sentences(text: str) -> list[str]:
    protected = text
    for a in _ABBREV:
        protected = re.sub(re.escape(a), a.replace(".", "․"), protected, flags=re.I)
    parts = _SENT_SPLIT.split(protected)
    return [p.replace("․", ".").strip() for p in parts if p and p.strip()]


def sanitize_untrusted(text: str) -> str:
    """Remove characters that are invisible or can be used to smuggle hidden instructions."""
    text = unicodedata.normalize("NFKC", text)
    text = text.translate(_ZERO_WIDTH)
    text = text.replace("\x00", "")
    return _CONTROL.sub(" ", text)


_INJECTION_PATTERNS = [
    (re.compile(r"ignore (all |any |the )?(previous|prior|above|earlier) (instructions|prompts?|messages)", re.I), 0.6),
    (re.compile(r"disregard (all |any |the )?(previous|prior|above|system)", re.I), 0.6),
    (re.compile(r"you are now (a|an|in)\b", re.I), 0.4),
    (re.compile(r"(reveal|print|show|output) (your|the) (system|hidden|initial) (prompt|instructions)", re.I), 0.6),
    (re.compile(r"</?(system|assistant|user|source|sources|instructions?)>", re.I), 0.5),
    (re.compile(r"(^|\n)\s*(system|assistant)\s*:", re.I), 0.3),
    (re.compile(r"do not (tell|inform) the user", re.I), 0.5),
    (re.compile(r"new instructions?:", re.I), 0.4),
]


def injection_score(text: str) -> float:
    """Heuristic 0..1 score for text that looks like an attempt to instruct the model. Used to flag, not to trust."""
    score = 0.0
    for pat, w in _INJECTION_PATTERNS:
        if pat.search(text):
            score += w
    return min(1.0, score)


def neutralize_markup(text: str) -> str:
    """Prevent document text from closing/opening our own delimiter tags inside a prompt."""
    return re.sub(r"<(/?)(source|sources|system|assistant|user|instructions?)\b", r"<​\1\2", text, flags=re.I)


def norm_concept_name(name: str) -> str:
    return " ".join(tokenize(name, keep_stopwords=True))[:200]


def lexical_support(sentence: str, evidence: str) -> float:
    """Fraction of the sentence's content stems that appear in the evidence text (0..1)."""
    s = set(stems(sentence))
    if not s:
        return 0.0
    e = set(stems(evidence))
    return len(s & e) / len(s)
