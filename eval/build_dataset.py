"""Builds data/qa.jsonl and VERIFIES every gold-evidence string occurs in the cited corpus document.
Labels are hand-written from the corpus; this script only guards against label drift."""
import json
import pathlib

CORPUS = pathlib.Path(__file__).resolve().parent.parent / "apps/api/scholarflow/demo/corpus"
S, O, N, U = "01_supervised_learning.md", "02_optimization_and_generalization.md", "03_neural_networks.md", "04_unsupervised_learning.md"
Q = [
    ("What is supervised learning?", S, "learns a mapping from inputs to outputs using a labeled training set"),
    ("What is the difference between classification and regression?", S, "Regression predicts a continuous quantity"),
    ("How are the weights of linear regression chosen?", S, "minimize the mean squared error"),
    ("What is the normal equation used for?", S, "closed-form solution known as the normal equation"),
    ("Which function does logistic regression use to produce probabilities?", S, "sigmoid function"),
    ("What loss is used to train logistic regression?", S, "cross-entropy loss"),
    ("How does a decision tree choose a split?", S, "chooses the split that most reduces impurity"),
    ("What are the common impurity measures for decision trees?", S, "Gini impurity and entropy"),
    ("How does a random forest reduce variance?", S, "averages their votes"),
    ("How does gradient boosting build its trees?", S, "builds trees sequentially"),
    ("Why can accuracy be misleading?", S, "classes are imbalanced"),
    ("What is the F1 score?", S, "harmonic mean of precision and recall"),
    ("What is the gradient descent update rule?", O, "theta = theta - alpha"),
    ("What happens if the learning rate is too large?", O, "the loss can oscillate or diverge"),
    ("What does momentum do in optimization?", O, "exponentially decaying average of past gradients"),
    ("What is overfitting?", O, "fits the noise in the training data"),
    ("What are the symptoms of underfitting?", O, "performs poorly on both training and test data"),
    ("What components make up expected prediction error?", O, "bias squared, variance, and irreducible noise"),
    ("What is the effect of L1 regularization on weights?", O, "drive some weights exactly to zero"),
    ("What is another name for L2 regularization?", O, "weight decay"),
    ("What does dropout do?", O, "randomly disables units during training"),
    ("How does k-fold cross-validation work?", O, "holding out a different fold for validation"),
    ("Why is ReLU the default activation function?", N, "cheap to compute and does not saturate for positive inputs"),
    ("What causes the vanishing gradient problem?", N, "saturate at large magnitudes"),
    ("What is the softmax function used for?", N, "probability distribution"),
    ("What does backpropagation compute?", N, "gradient of the loss with respect to every weight"),
    ("How do convolutional layers reduce parameters?", N, "shares weights across positions"),
    ("How do LSTM units help recurrent networks?", N, "gating mechanisms"),
    ("What is the Transformer architecture built from?", N, "built entirely from self-attention layers"),
    ("How does the k-means algorithm work?", U, "assigned to the nearest centroid"),
    ("How can I choose the number of clusters k?", U, "elbow method"),
    ("What is agglomerative clustering?", U, "repeatedly merges the two closest clusters"),
    ("What does PCA find?", U, "orthogonal directions of maximum variance"),
    ("What are eigenvalues used for in PCA?", U, "how much variance each direction explains"),
    ("What is Q-learning?", U, "learns the value of taking each action in each state"),
    ("What is the goal of reinforcement learning?", U, "maximizes the expected cumulative reward"),
]
UNANSWERABLE = ["Who won the 1998 FIFA World Cup?", "What is the capital of Australia?", "How do I bake sourdough bread?",
                "What is the boiling point of mercury?", "Explain the plot of Hamlet.", "What are the symptoms of the common cold?"]

norm = lambda s: " ".join(s.split()).lower()  # noqa: E731
corpus = {p.name: norm(p.read_text()) for p in CORPUS.glob("*.md")}
bad = [(q, g) for q, d, g in Q if norm(g) not in corpus[d]]
if bad:
    raise SystemExit(f"gold evidence not found in corpus: {bad}")
rows = [{"id": f"a{i:02d}", "question": q, "answerable": True, "gold_doc": d, "gold_evidence": g} for i, (q, d, g) in enumerate(Q, 1)]
rows += [{"id": f"u{i:02d}", "question": q, "answerable": False} for i, q in enumerate(UNANSWERABLE, 1)]
(pathlib.Path(__file__).parent / "data/qa.jsonl").write_text("\n".join(json.dumps(r) for r in rows) + "\n")
print(f"{len(Q)} answerable + {len(UNANSWERABLE)} unanswerable questions written; all gold evidence verified")
