"""Multinomial logit with normal priors, fitted by Newton's method.

Outcome 0 is the reference. Coefficients have shape (features, outcomes - 1).
"""

from dataclasses import dataclass
from statistics import NormalDist

import numpy as np
from numpy.typing import NDArray

Array = NDArray[np.float64]
MAX_ITERATIONS = 50
TOLERANCE = 1e-8
GIBBS_BURN_IN = 1_000
GIBBS_THINNING = 10
MIN_PROBABILITY = 1e-300
STANDARD_NORMAL = NormalDist()


@dataclass(frozen=True)
class Fit:
    coefficients: Array
    covariance: Array  # of coefficients.T.ravel(), so grouped by outcome


def probabilities(design: Array, coefficients: Array) -> Array:
    """Outcome probabilities, including the reference outcome in column 0."""
    scores = design @ coefficients
    scores = np.concatenate([np.zeros((*scores.shape[:-1], 1)), scores], axis=-1)
    exponentials = np.exp(scores - scores.max(axis=-1, keepdims=True))
    return exponentials / exponentials.sum(axis=-1, keepdims=True)


def _hessian(products: Array, probs: Array, weights: Array, precision: Array) -> Array:
    """Second derivatives. products holds each row's feature-by-feature products."""
    features, free = precision.shape
    left, right = np.triu_indices(free)
    curvature = weights[:, None] * probs[:, left + 1] * ((left == right) - probs[:, right + 1])
    upper, across = np.triu_indices(features)
    totals = products.T @ curvature
    blocks = np.zeros((free, free, features, features))
    blocks[left[:, None], right[:, None], upper, across] = totals.T
    blocks[left[:, None], right[:, None], across, upper] = totals.T
    blocks[right, left] = blocks[left, right]
    matrix = blocks.transpose(0, 2, 1, 3).reshape(features * free, features * free)
    return matrix + np.diag(precision.T.ravel())


def fit(
    design: Array,
    outcome: NDArray[np.int64],
    precision: Array,
    weights: Array | None = None,
    start: Array | None = None,
) -> Fit:
    """Posterior mode and its normal approximation, under zero-mean normal priors."""
    weights = np.ones(len(outcome)) if weights is None else weights
    free = precision.shape[1]
    observed = np.eye(free + 1)[outcome][:, 1:]
    upper, across = np.triu_indices(design.shape[1])
    products = design[:, upper] * design[:, across]
    coefficients = np.zeros(precision.shape) if start is None else start

    def objective(candidate: Array) -> float:
        chosen = probabilities(design, candidate)[np.arange(len(outcome)), outcome]
        return float(-(weights @ np.log(chosen)) + 0.5 * (precision * candidate**2).sum())

    value = objective(coefficients)
    for _ in range(MAX_ITERATIONS):
        probs = probabilities(design, coefficients)
        residual = weights[:, None] * (probs[:, 1:] - observed)
        gradient = (design.T @ residual + precision * coefficients).T.ravel()
        hessian = _hessian(products, probs, weights, precision)
        step = np.linalg.solve(hessian, gradient)
        if gradient @ step < TOLERANCE:
            return Fit(coefficients, np.linalg.inv(hessian))
        scale = 1.0
        while True:
            candidate = coefficients - scale * step.reshape(free, -1).T
            candidate_value = objective(candidate)
            if candidate_value <= value or scale < 1e-6:
                break
            scale /= 2
        coefficients, value = candidate, candidate_value
    raise RuntimeError(f"no convergence after {MAX_ITERATIONS} iterations")


def _sample_positive(mean: Array, covariance: Array, draws: int, rng: np.random.Generator) -> Array:
    """Gibbs draws from a normal distribution with every component limited to positive values."""
    size = mean.size
    precision = np.linalg.inv(covariance)
    spread = 1 / np.sqrt(np.diag(precision))
    pull = -precision * spread[:, None] ** 2
    np.fill_diagonal(pull, 0.0)
    sweeps = GIBBS_BURN_IN + draws * GIBBS_THINNING
    uniforms = 1 - rng.random((sweeps, size))
    current = np.maximum(mean, spread)
    kept = np.empty((draws, size))
    for sweep in range(sweeps):
        for j in range(size):
            center = mean[j] + pull[j] @ (current - mean)
            above_zero = STANDARD_NORMAL.cdf(center / spread[j])
            tail = max(uniforms[sweep, j] * above_zero, MIN_PROBABILITY)
            current[j] = center - spread[j] * STANDARD_NORMAL.inv_cdf(min(tail, 1 - 1e-16))
        done = sweep - GIBBS_BURN_IN
        if done >= 0 and done % GIBBS_THINNING == 0:
            kept[done // GIBBS_THINNING] = current
    return kept


def sample(
    fitted: Fit, draws: int, rng: np.random.Generator, positive_feature: int | None = None
) -> Array:
    """Draw coefficients from the normal approximation, shape (draws, features, outcomes - 1).

    With positive_feature set, that feature's coefficient is limited to positive values for
    every outcome. Those coefficients are drawn first, then the rest given their values.
    """
    features, free = fitted.coefficients.shape
    center = fitted.coefficients.T.ravel()
    covariance = fitted.covariance
    values = np.empty((draws, center.size))
    limited = np.zeros(center.size, dtype=bool)
    if positive_feature is not None:
        limited[positive_feature::features] = True
        values[:, limited] = _sample_positive(
            center[limited], covariance[np.ix_(limited, limited)], draws, rng
        )
    rest = ~limited
    mean, spread = np.tile(center[rest], (draws, 1)), covariance[np.ix_(rest, rest)]
    if positive_feature is not None:
        cross = covariance[np.ix_(rest, limited)]
        gain = np.linalg.solve(covariance[np.ix_(limited, limited)], cross.T).T
        mean = mean + (values[:, limited] - center[limited]) @ gain.T
        spread = spread - gain @ cross.T
    noise = rng.standard_normal((draws, int(rest.sum())))
    values[:, rest] = mean + noise @ np.linalg.cholesky(spread).T
    return values.reshape(draws, free, features).transpose(0, 2, 1)
