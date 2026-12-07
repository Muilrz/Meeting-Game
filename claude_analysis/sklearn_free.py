"""Tiny metric helpers so the analysis needs no extra dependency."""

from __future__ import annotations

import numpy as np
from scipy.stats import rankdata


def auc(y, score) -> float:
    """Area under the ROC curve (Mann-Whitney form, ties averaged)."""
    y = np.asarray(y).astype(bool)
    r = rankdata(np.asarray(score, dtype=float))
    n1, n0 = y.sum(), (~y).sum()
    return float((r[y].sum() - n1 * (n1 + 1) / 2) / (n1 * n0))


def log_loss(y, p, eps: float = 1e-12) -> float:
    y = np.asarray(y, dtype=float)
    p = np.clip(np.asarray(p, dtype=float), eps, 1 - eps)
    return float(-(y * np.log(p) + (1 - y) * np.log(1 - p)).mean())


def brier(y, p) -> float:
    return float(((np.asarray(p) - np.asarray(y, dtype=float)) ** 2).mean())
