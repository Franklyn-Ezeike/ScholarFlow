# Spaced repetition (SM-2)
**File:** `services/sm2.py` (pure functions, 100% unit-tested).

Each card has an *ease factor* (starts 2.5) and an *interval*. Remember it (quality ≥ 3): the next gap is 1 day, then 6, then `previous × ease`. Forget it: back to 1 day, ease drops. Ease changes by `0.1 − (5−q)(0.08 + (5−q)·0.02)`, floored at 1.3, so hard cards come back more often. The UI buttons show the interval each answer would produce (`preview`). `review_logs` keeps every review, which powers the retention chart.
