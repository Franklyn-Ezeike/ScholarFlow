"""Study plan scheduling (pure, deterministic).

1. Slots: every day from today up to (but excluding) the exam day offers floor(minutes_per_day / session_len) slots (>=1).
2. Reserved: the final day is "review the weakest topics"; the day before it (if the horizon is >= 4 days) starts with a
   timed mock exam.
3. Priority weight of a topic:  w = (0.3 + 0.7 * importance) * (1.1 - mastery) * (1 + 0.5 * min(due_cards, 8) / 8)
   Unassessed topics are treated as mastery 0.4 (assume partial knowledge but prioritise finding out).
4. Allocation: slots_t = max(1, round(w_t / sum(w) * free_slots)), trimmed/extended to exactly fit free_slots.
5. Interleaving ("stride scheduling"): the j-th slot of topic t gets virtual time (j + 0.5) / slots_t; all (vt, topic) pairs are
   sorted and poured into the free slots in date order, which spaces each topic's sessions evenly across the horizon."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta


@dataclass
class TopicInput:
    concept_id: str | None
    name: str
    mastery: float
    importance: float = 0.5
    due_cards: int = 0
    status: str = "unassessed"


@dataclass
class PlannedSession:
    day: date
    minutes: int
    activity: str
    concept_id: str | None
    title: str
    rationale: str


def topic_weight(t: TopicInput) -> float:
    m = 0.4 if t.status == "unassessed" else t.mastery
    return (0.3 + 0.7 * t.importance) * max(0.05, 1.1 - m) * (1 + 0.5 * min(t.due_cards, 8) / 8)


def _allocate(weights: list[float], total: int) -> list[int]:
    if total <= 0:
        return [0] * len(weights)
    s = sum(weights) or 1.0
    alloc = [max(1, round(w / s * total)) for w in weights]
    while sum(alloc) > total:  # trim from the largest allocation that is > 1
        i = max(range(len(alloc)), key=lambda k: (alloc[k], -weights[k]))
        if alloc[i] <= 1:
            break
        alloc[i] -= 1
    while sum(alloc) < total:
        i = max(range(len(alloc)), key=lambda k: weights[k] / alloc[k])
        alloc[i] += 1
    return alloc


def build_plan(*, today: date, exam_date: date, minutes_per_day: int, topics: list[TopicInput],
               session_len: int = 30) -> list[PlannedSession]:
    if exam_date <= today:
        raise ValueError("exam_date must be after today")
    if minutes_per_day < 10:
        raise ValueError("minutes_per_day must be at least 10")
    slen = min(session_len, minutes_per_day)
    per_day = max(1, minutes_per_day // slen)
    days = [today + timedelta(days=i) for i in range((exam_date - today).days)]
    slots: list[tuple[date, int]] = [(d, k) for d in days for k in range(per_day)]
    sessions: list[PlannedSession] = []
    weakest = sorted(topics, key=lambda t: (0.4 if t.status == "unassessed" else t.mastery))
    free = list(slots)

    final_day = days[-1]
    final_slots = [s for s in free if s[0] == final_day]
    free = [s for s in free if s[0] != final_day]
    for k, _s in enumerate(final_slots):
        t = weakest[k % len(weakest)] if weakest else None
        sessions.append(PlannedSession(final_day, slen, "review", t.concept_id if t else None,
                                       f"Final review: {t.name}" if t else "Final review of all materials",
                                       "Last day before the exam: revisit your weakest topics." if t else "Last day before the exam."))
    if len(days) >= 4:
        mock_day = days[-2]
        mock_slots_needed = min(max(1, -(-60 // slen)), per_day)
        taken = [s for s in free if s[0] == mock_day][:mock_slots_needed]
        free = [s for s in free if s not in taken]
        sessions.append(PlannedSession(mock_day, min(60, slen * len(taken)), "mock_exam", None, "Timed mock exam",
                                       "Simulates exam conditions and refreshes mastery estimates before the final review."))

    if topics and free:
        weights = [topic_weight(t) for t in topics]
        alloc = _allocate(weights, len(free))
        order: list[tuple[float, float, int, int]] = []
        for ti, a in enumerate(alloc):
            for j in range(a):
                order.append(((j + 0.5) / a, topics[ti].mastery, ti, j))
        order.sort()
        for (_, _, ti, j), (d, _) in zip(order, free, strict=False):
            t = topics[ti]
            if j == 0:
                activity = "learn" if t.status in ("weak", "unassessed") else "review"
            else:
                activity = ["flashcards", "practice"][(j - 1) % 2]
            label = {"learn": "Learn", "review": "Review", "flashcards": "Flashcards:", "practice": "Practice:"}[activity]
            why = (f"Mastery {t.mastery:.0%} ({t.status})" if t.status != "unassessed" else "Not yet assessed")
            why += f"; priority weight {topic_weight(t):.2f}" + (f"; {t.due_cards} cards due" if t.due_cards else "")
            sessions.append(PlannedSession(d, slen, activity, t.concept_id, f"{label} {t.name}", why))
    elif free:
        for d, _ in free:
            sessions.append(PlannedSession(d, slen, "learn", None, "Study course materials",
                                           "No topics extracted yet — build the knowledge graph for targeted sessions."))
    sessions.sort(key=lambda s: (s.day, {"mock_exam": 0}.get(s.activity, 1)))
    return sessions
