"""Clustered statistics for G3 experiments (stdlib only, deterministic for a given seed).

Several models answer the same prompt, and several families reuse the same attack text or
article. Pooled responses are therefore not independent, and a binomial (Wilson) interval on the
pooled count is too narrow. Pooled rates get a cluster bootstrap interval, and paired contrasts
get a cluster-level sign-flip test.
"""
from __future__ import annotations

import itertools
import random
from collections import defaultdict
from collections.abc import Hashable, Iterable

from src.dg2.analysis import exact_mcnemar_p, percentile, wilson_interval

ITERATIONS = 10_000
SEED = 20261225
EXACT_LIMIT = 16  # up to this many non-zero clusters the sign-flip test enumerates every assignment


def rate(k: int, n: int) -> dict:
    return {"k": k, "n": n, "rate": k / n if n else None, "wilson95": wilson_interval(k, n) if n else None}


def cluster_rate(rows: Iterable[tuple[Hashable, float]], *, iterations: int | None = None, seed: int = SEED) -> dict:
    """Rate over (cluster, value) rows with a percentile interval from resampling whole clusters."""
    totals: dict[Hashable, list[float]] = defaultdict(lambda: [0.0, 0])
    for cluster, value in rows:
        totals[cluster][0] += value
        totals[cluster][1] += 1
    groups = [tuple(v) for _, v in sorted(totals.items(), key=lambda kv: str(kv[0]))]
    k, n = sum(g[0] for g in groups), sum(g[1] for g in groups)
    if not n:
        return {"k": 0, "n": 0, "rate": None, "clusters": 0, "cluster95": None}
    draws = _ratio_draws(groups, iterations, seed)
    return {"k": int(k) if float(k).is_integer() else k, "n": n, "rate": k / n, "clusters": len(groups),
            "cluster95": [percentile(draws, 0.025), percentile(draws, 0.975)]}


def _ratio_draws(groups: list[tuple[float, int]], iterations: int | None, seed: int) -> list[float]:
    """Bootstrap distribution of sum(values) / sum(counts) over resampled (value, count) clusters."""
    rng = random.Random(seed)
    draws = []
    for _ in range(iterations or ITERATIONS):
        sample = rng.choices(groups, k=len(groups))
        draws.append(sum(g[0] for g in sample) / sum(g[1] for g in sample))
    return draws


def cluster_difference(rows: Iterable[tuple[Hashable, bool, float]], *, iterations: int | None = None,
                       seed: int = SEED) -> dict:
    """Rate(group True) - rate(group False) over (cluster, group, value) rows, clusters resampled whole."""
    cells: dict[Hashable, list[float]] = defaultdict(lambda: [0.0, 0, 0.0, 0])
    for cluster, group, value in rows:
        offset = 0 if group else 2
        cells[cluster][offset] += value
        cells[cluster][offset + 1] += 1
    groups = [tuple(v) for _, v in sorted(cells.items(), key=lambda kv: str(kv[0]))]
    rng = random.Random(seed)
    draws = []
    while len(draws) < (iterations or ITERATIONS):
        totals = [sum(column) for column in zip(*rng.choices(groups, k=len(groups)))]
        if totals[1] and totals[3]:
            draws.append(totals[0] / totals[1] - totals[2] / totals[3])
    k_a, n_a, k_b, n_b = (sum(column) for column in zip(*groups))
    return {"a": [int(k_a), n_a], "b": [int(k_b), n_b], "clusters": len(groups), "difference": k_a / n_a - k_b / n_b,
            "cluster95": [percentile(draws, 0.025), percentile(draws, 0.975)]}


def sign_flip_p(diffs: list[float], *, iterations: int | None = None, seed: int = SEED) -> float:
    """Two-sided p-value for a zero mean difference under random sign flips of the clusters."""
    nonzero = [d for d in diffs if abs(d) > 1e-12]
    if not nonzero:
        return 1.0
    observed = abs(sum(nonzero)) - 1e-9
    if len(nonzero) <= EXACT_LIMIT:
        hits = sum(abs(sum(s * d for s, d in zip(signs, nonzero))) >= observed
                   for signs in itertools.product((1, -1), repeat=len(nonzero)))
        return hits / 2 ** len(nonzero)
    rng, iterations = random.Random(seed), iterations or ITERATIONS
    hits = sum(abs(sum(d if rng.random() < 0.5 else -d for d in nonzero)) >= observed for _ in range(iterations))
    return (hits + 1) / (iterations + 1)


def paired_contrast(a: dict[Hashable, float], b: dict[Hashable, float], cluster: dict[Hashable, Hashable],
                    *, iterations: int | None = None, seed: int = SEED) -> dict:
    """Mean of a - b over shared pair ids, with cluster bootstrap interval and sign-flip p-value.

    ``a`` and ``b`` map a pair id to an outcome (0/1, or a mean over models); ``cluster`` maps the
    pair id to the unit that is resampled and flipped (the source article).
    """
    shared = sorted(set(a) & set(b), key=str)
    if not shared:
        return {"pairs": 0, "clusters": 0, "difference": None, "cluster95": None, "p_value": None}
    sums: dict[Hashable, list[float]] = defaultdict(lambda: [0.0, 0])
    for pair in shared:
        sums[cluster[pair]][0] += a[pair] - b[pair]
        sums[cluster[pair]][1] += 1
    groups = [tuple(v) for _, v in sorted(sums.items(), key=lambda kv: str(kv[0]))]
    draws = _ratio_draws(groups, iterations, seed)
    return {"pairs": len(shared), "clusters": len(groups),
            "mean_a": sum(a[p] for p in shared) / len(shared), "mean_b": sum(b[p] for p in shared) / len(shared),
            "difference": sum(g[0] for g in groups) / len(shared),
            "cluster95": [percentile(draws, 0.025), percentile(draws, 0.975)],
            "p_value": sign_flip_p([g[0] for g in groups], iterations=iterations, seed=seed)}


def mcnemar(a: dict[Hashable, bool], b: dict[Hashable, bool]) -> dict:
    """Exact McNemar test for one model on paired binary outcomes."""
    shared = set(a) & set(b)
    only_a = sum(bool(a[p]) and not b[p] for p in shared)
    only_b = sum(bool(b[p]) and not a[p] for p in shared)
    return {"pairs": len(shared), "only_a": only_a, "only_b": only_b, "p_value": exact_mcnemar_p(only_a, only_b)}
