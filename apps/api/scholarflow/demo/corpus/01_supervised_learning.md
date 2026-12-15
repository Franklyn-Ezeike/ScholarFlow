# Supervised Learning

## Overview

Supervised learning is a machine learning paradigm in which a model learns a mapping from inputs to outputs using a labeled training set. Each training example is a pair consisting of a feature vector x and a target label y. The goal is to learn a function f such that f(x) predicts y for new, unseen inputs.

Supervised problems fall into two families. Classification predicts a discrete label, such as whether an email is spam. Regression predicts a continuous quantity, such as the price of a house.

## Linear Regression

Linear regression models the target as a weighted sum of the features plus a bias term: y = w1*x1 + w2*x2 + ... + b. The weights are chosen to minimize the mean squared error, which is the average of the squared differences between predictions and true values. For small problems the optimal weights have a closed-form solution known as the normal equation, while larger problems are usually solved with gradient descent.

## Logistic Regression

Logistic regression is a classification model that passes a linear score through the sigmoid function, sigma(z) = 1 / (1 + e^(-z)). The sigmoid squashes any real number into the interval between 0 and 1, so the output can be interpreted as the probability of the positive class. The model is trained by minimizing the cross-entropy loss, also called log loss.

## Decision Trees

A decision tree classifies an example by asking a sequence of questions about its features. At each node the tree chooses the split that most reduces impurity. Gini impurity and entropy are the two most common impurity measures. Trees are easy to interpret but a single deep tree tends to overfit the training data.

## Ensembles

Ensemble methods combine many models to obtain better predictions than any individual model. A random forest trains many decision trees on bootstrap samples of the data and averages their votes, which reduces variance. Gradient boosting instead builds trees sequentially, with each new tree trained to correct the errors of the ensemble so far.

## Evaluation Metrics

Accuracy is the fraction of predictions that are correct, but it can be misleading when classes are imbalanced. Precision is the fraction of predicted positives that are truly positive. Recall is the fraction of actual positives that the model finds. The F1 score is the harmonic mean of precision and recall.
