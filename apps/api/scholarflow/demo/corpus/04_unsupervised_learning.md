# Unsupervised Learning

## Overview

Unsupervised learning discovers structure in data that has no labels. Typical tasks are clustering, dimensionality reduction, and density estimation. Because there is no ground truth, evaluating unsupervised models is often harder than evaluating supervised ones.

## K-Means Clustering

K-means partitions data into k clusters by alternating two steps. In the assignment step every point is assigned to the nearest centroid. In the update step each centroid is moved to the mean of the points assigned to it. The algorithm minimizes the within-cluster sum of squared distances and converges to a local optimum, so it is usually run several times with different random initializations. The number of clusters k must be chosen in advance, and the elbow method is a common heuristic for selecting it.

## Hierarchical Clustering

Hierarchical clustering builds a tree of clusters called a dendrogram. Agglomerative clustering starts with each point as its own cluster and repeatedly merges the two closest clusters. The definition of closeness is the linkage criterion, such as single, complete, or average linkage.

## Principal Component Analysis

Principal component analysis, or PCA, is a dimensionality reduction technique that finds orthogonal directions of maximum variance in the data. The directions are the eigenvectors of the covariance matrix, and the corresponding eigenvalues measure how much variance each direction explains. Projecting the data onto the top components compresses it while preserving as much variance as possible.

## Reinforcement Learning

Reinforcement learning is a third paradigm in which an agent learns by interacting with an environment and receiving rewards. The agent's goal is to learn a policy that maximizes the expected cumulative reward. The Markov decision process is the standard mathematical framework, and Q-learning is a classic algorithm that learns the value of taking each action in each state.
