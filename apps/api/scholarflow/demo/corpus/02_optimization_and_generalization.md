# Optimization and Generalization

## Gradient Descent

Gradient descent is an iterative optimization algorithm that minimizes a loss function by repeatedly moving the parameters in the direction opposite to the gradient. The update rule is theta = theta - alpha * grad L(theta), where alpha is the learning rate. If the learning rate is too large the loss can oscillate or diverge, and if it is too small training becomes very slow.

Stochastic gradient descent, abbreviated SGD, estimates the gradient from a single example or a small mini-batch rather than the whole dataset. This makes each step cheap and adds noise that can help the optimizer escape shallow local minima. Momentum accumulates an exponentially decaying average of past gradients to smooth the updates, and the Adam optimizer additionally adapts the step size for each parameter.

## Overfitting and Underfitting

Overfitting happens when a model fits the noise in the training data and therefore performs much worse on new data than on the training set. Underfitting happens when a model is too simple to capture the underlying pattern, so it performs poorly on both training and test data. The gap between training error and validation error is the usual signal for diagnosing which problem is occurring.

## The Bias-Variance Tradeoff

The expected prediction error of a model can be decomposed into bias squared, variance, and irreducible noise. Bias is the error caused by overly simple assumptions, while variance is the error caused by sensitivity to the particular training sample. Increasing model complexity typically lowers bias but raises variance, so the best model balances the two.

## Regularization

Regularization discourages complex models by adding a penalty to the loss. L2 regularization, also known as ridge regression or weight decay, adds the sum of squared weights and shrinks all weights toward zero. L1 regularization, used in the lasso, adds the sum of absolute weights and tends to drive some weights exactly to zero, which produces sparse models. Dropout is a regularization technique for neural networks that randomly disables units during training.

## Cross-Validation

Cross-validation estimates how well a model will generalize. In k-fold cross-validation the data is split into k equal folds; the model is trained k times, each time holding out a different fold for validation, and the k scores are averaged. A separate test set should be touched only once, at the very end, to report the final performance.
