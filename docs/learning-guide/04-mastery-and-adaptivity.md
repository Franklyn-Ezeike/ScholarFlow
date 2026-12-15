# Mastery and adaptivity
**File:** `services/mastery.py`, aggregated in `services/learning.py`.

Think of each answer as a coin flip that reveals your skill. Start with no opinion (Beta(1,1)); each correct answer adds weight to "knows it", each wrong one to "doesn't". Old evidence counts less (half-life 21 days); hard questions count more; flashcards count less than exams. The result is a mean (mastery), a confidence (how much evidence) and a pessimistic bound. Because it is a closed formula, the UI can print *exactly* why a topic has its score. Weak topics get easier quizzes first; strong ones get harder items (`target_difficulty`), and recommendations are simple prioritised rules over these numbers.
