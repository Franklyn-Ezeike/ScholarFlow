"""Explainable topic mastery model (Beta-Bernoulli with recency decay).

Each piece of evidence i has an outcome s_i in [0,1] (exam score fraction, or mapped flashcard quality) and a weight
    w_i = 0.5 ** (age_days / HALF_LIFE) * source_weight * difficulty_weight
Posterior is Beta(alpha, beta) with a uniform prior Beta(1,1):
    alpha = 1 + sum(w_i * s_i),  beta = 1 + sum(w_i * (1 - s_i))
    mastery    = alpha / (alpha + beta)                      (posterior mean)
    n_eff      = sum(w_i)                                    (effective evidence)
    confidence = n_eff / (n_eff + 4)
    lower      = mastery - posterior std-dev                 (pessimistic estimate used for prioritisation)
Everything is deterministic and returned with a human-readable breakdown so the number can be audited."""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import datetime

HALF_LIFE_DAYS = 21.0
SOURCE_WEIGHT = {"exam": 1.0, "flashcard": 0.6}
DIFFICULTY_WEIGHT = {"easy": 0.8, "medium": 1.0, "hard": 1.25}
FLASHCARD_OUTCOME = {0: 0.0, 1: 0.0, 2: 0.25, 3: 0.6, 4: 0.85, 5: 1.0}
MIN_EVIDENCE = 0.5


@dataclass(frozen=True)
class Evidence:
    source: str  # "exam" | "flashcard"
    outcome: float  # 0..1
    at: datetime
    difficulty: str = "medium"


@dataclass
class TopicMastery:
    mastery: float
    confidence: float
    lower: float
    n_eff: float
    status: str  # unassessed | weak | developing | strong
    n_events: int
    breakdown: dict[str, dict[str, float]] = field(default_factory=dict)
    explanation: str = ""


def flashcard_outcome(quality: int) -> float:
    return FLASHCARD_OUTCOME[max(0, min(5, quality))]


def weight(e: Evidence, now: datetime) -> float:
    age = max(0.0, (now - e.at).total_seconds() / 86400)
    return (0.5 ** (age / HALF_LIFE_DAYS)) * SOURCE_WEIGHT.get(e.source, 1.0) * DIFFICULTY_WEIGHT.get(e.difficulty, 1.0)


def classify(mastery: float, n_eff: float) -> str:
    if n_eff < MIN_EVIDENCE:
        return "unassessed"
    if mastery < 0.6:
        return "weak"
    if mastery < 0.8:
        return "developing"
    return "strong"


def compute_mastery(events: list[Evidence], now: datetime) -> TopicMastery:
    a, b, n_eff = 1.0, 1.0, 0.0
    breakdown: dict[str, dict[str, float]] = {}
    for e in events:
        w = weight(e, now)
        a += w * e.outcome
        b += w * (1 - e.outcome)
        n_eff += w
        d = breakdown.setdefault(e.source, {"events": 0, "weighted_total": 0.0, "weighted_correct": 0.0})
        d["events"] += 1
        d["weighted_total"] += w
        d["weighted_correct"] += w * e.outcome
    mean = a / (a + b)
    sd = math.sqrt(a * b / ((a + b) ** 2 * (a + b + 1)))
    conf = n_eff / (n_eff + 4)
    status = classify(mean, n_eff)
    for d in breakdown.values():
        d["accuracy"] = round(d["weighted_correct"] / d["weighted_total"], 3) if d["weighted_total"] else 0.0
        d["weighted_total"], d["weighted_correct"] = round(d["weighted_total"], 3), round(d["weighted_correct"], 3)
    if not events:
        text = "No evidence yet: take a practice exam or review flashcards on this topic."
    else:
        parts = [f"{int(v['events'])} {k} event(s) at {v['accuracy']:.0%} recency-weighted accuracy" for k, v in breakdown.items()]
        text = (f"Mastery {mean:.0%} = Beta posterior mean from {len(events)} event(s) ({n_eff:.1f} effective after "
                f"{HALF_LIFE_DAYS:.0f}-day half-life decay): " + "; ".join(parts) + f". Confidence {conf:.0%}.")
    return TopicMastery(round(mean, 4), round(conf, 4), round(max(0.0, mean - sd), 4), round(n_eff, 3), status,
                        len(events), breakdown, text)


def target_difficulty(m: TopicMastery) -> str:
    """Adaptive difficulty: weaker topics get easier items first; strong topics get harder items."""
    if m.n_events == 0:
        return "medium"
    if m.mastery < 0.45:
        return "easy"
    if m.mastery < 0.75:
        return "medium"
    return "hard"


def recommend(topics: list[dict], *, due_cards: int, days_to_exam: int | None, has_exam_history: bool) -> list[dict]:
    """Rule-based, prioritised recommendations. `topics`: dicts with name, concept_id, mastery, status, confidence."""
    recs: list[dict] = []
    if due_cards:
        recs.append({"kind": "flashcards", "priority": 0.9 + min(due_cards, 50) / 1000, "title": f"Review {due_cards} due flashcard{'s' if due_cards != 1 else ''}",
                     "reason": "Spaced repetition works best when reviews happen on schedule.", "concept_id": None})
    weak = sorted([t for t in topics if t["status"] == "weak"], key=lambda t: t["mastery"])
    for t in weak[:3]:
        recs.append({"kind": "practice", "priority": 0.8 + (0.6 - t["mastery"]) * 0.2, "concept_id": t["concept_id"],
                     "title": f"Practice “{t['name']}”",
                     "reason": f"Mastery is {t['mastery']:.0%} (weak) — a short adaptive quiz will help most here."})
    un = [t for t in topics if t["status"] == "unassessed"]
    if un:
        recs.append({"kind": "assess", "priority": 0.55, "concept_id": un[0]["concept_id"], "title": f"Check your knowledge of {len(un)} untested topic{'s' if len(un) != 1 else ''}",
                     "reason": "No evidence yet, so mastery for these topics is unknown."})
    if days_to_exam is not None and days_to_exam <= 7 and (not has_exam_history or weak):
        recs.append({"kind": "mock_exam", "priority": 0.85, "concept_id": None, "title": "Take a timed practice exam",
                     "reason": f"Your exam is in {days_to_exam} day(s); a timed run builds exam-condition recall."})
    return sorted(recs, key=lambda r: -r["priority"])
