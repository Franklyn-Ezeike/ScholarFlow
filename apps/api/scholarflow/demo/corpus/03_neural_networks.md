# Neural Networks

## Perceptrons and Layers

A neuron computes a weighted sum of its inputs, adds a bias, and applies a nonlinear activation function. A feedforward neural network stacks layers of neurons: an input layer, one or more hidden layers, and an output layer. Without nonlinear activations a stack of layers would collapse into a single linear transformation, so the activation function is essential.

## Activation Functions

The ReLU activation, defined as max(0, z), is the default choice in most modern networks because it is cheap to compute and does not saturate for positive inputs. The sigmoid and tanh functions saturate at large magnitudes, which causes the vanishing gradient problem in deep networks. The softmax function converts a vector of scores into a probability distribution and is used in the output layer for multi-class classification.

## Backpropagation

Backpropagation is the algorithm used to compute the gradient of the loss with respect to every weight in a network. It applies the chain rule of calculus layer by layer, starting from the output and moving backward, reusing intermediate results from the forward pass. The resulting gradients are then used by an optimizer such as SGD or Adam to update the weights.

## Convolutional Networks

A convolutional neural network, or CNN, is designed for grid-like data such as images. Instead of connecting every input to every neuron, a convolutional layer slides a small filter across the image, which shares weights across positions and greatly reduces the number of parameters. Pooling layers downsample feature maps to gain some translation invariance.

## Recurrent Networks and Attention

Recurrent neural networks process sequences one element at a time while carrying a hidden state. They suffer from vanishing gradients on long sequences, which LSTM units mitigate with gating mechanisms. The attention mechanism lets a model weigh all positions of a sequence when computing each output, and the Transformer architecture is built entirely from self-attention layers, which allows training to be parallelized across the sequence.
