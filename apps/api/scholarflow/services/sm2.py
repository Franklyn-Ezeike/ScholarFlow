"""SM-2 spaced repetition (Wozniak, 1990), pure functions.

State: (repetitions n, ease factor EF, interval I days). Review quality q in {0..5}; q >= 3 is a successful recall.
  q <  3 : n <- 0, I <- 1                       (lapse: relearn tomorrow)
  q >= 3 : n <- n+1; I <- 1 if n==1, 6 if n==2, else round(I_prev * EF)
  always : EF <- max(1.3, EF + 0.1 - (5-q) * (0.08 + (5-q) * 0.02))
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta

MIN_EF = 1.3
BUTTONS = {"again": 1, "hard": 3, "good": 4, "easy": 5}


@dataclass(frozen=True)
class CardState:
    repetitions: int = 0
    ease: float = 2.5
    interval_days: int = 0
    lapses: int = 0


def next_ease(ease: float, q: int) -> float:
    return max(MIN_EF, ease + 0.1 - (5 - q) * (0.08 + (5 - q) * 0.02))


def review(state: CardState, quality: int) -> CardState:
    if not 0 <= quality <= 5:
        raise ValueError("quality must be in 0..5")
    ease = next_ease(state.ease, quality)
    if quality < 3:
        return CardState(0, ease, 1, state.lapses + 1)
    n = state.repetitions + 1
    if n == 1:
        interval = 1
    elif n == 2:
        interval = 6
    else:
        interval = max(1, round(state.interval_days * state.ease))  # uses EF *before* this review, per the original spec
    return CardState(n, ease, interval, state.lapses)


def due_date(now: datetime, state: CardState) -> datetime:
    return now + timedelta(days=state.interval_days)


def preview(state: CardState) -> dict[str, int]:
    """Interval (days) each answer button would produce — shown on the buttons in the UI."""
    return {name: review(state, q).interval_days for name, q in BUTTONS.items()}
