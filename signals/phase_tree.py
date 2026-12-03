"""A second learned alternative to the rule-based luteal-rise detector (D15), alongside
phase_model.py's logistic regression: a small random forest (bagged, shallow decision trees)
over the same baseline-relative deltas (temp, RHR, HRV vs her own baseline). Pure Python, no new
dependency — see phase_model.py's docstring for why that matters here.

Reuses phase_model.py's featurization (deltas_by_day, featurize, FEATURES, FEATURE_NAMES) so both
models see identical inputs and are directly comparable on the same held-out split.

D15: ships only if it beats the rules on held-out test people. A tree ensemble has more capacity
to memorize train than the 6-feature logistic regression does, which is a bigger risk with only
~27 train people — trees here are kept deliberately shallow (MAX_DEPTH_GRID tops out at 4) and
each leaf needs MIN_LEAF rows, and evals/signals/run_phase_tree.py picks depth by the same
person-level k-fold CV phase_model's eval uses (evals/signals/cv.py), not by train-scoring.

D15 also flags trained weights as a grey area under the mcPHASES DUA (D18): don't commit a
trained Forest (to_json'd) until the team or instructor has confirmed that's fine.
"""

from __future__ import annotations

import json
import random
from dataclasses import dataclass
from datetime import date

from contracts import DailyRecord
from signals.phase_model import FEATURE_NAMES, FEATURES, deltas_by_day, featurize  # noqa: F401

N_TREES = 50
MAX_DEPTH_GRID = [2, 3, 4]
MIN_LEAF = 20  # a leaf needs at least this many rows: keeps splits from chasing noise this small
FEATURE_SUBSET = 3  # of 6 features, considered at each split (classic random-forest subsampling)


@dataclass(frozen=True)
class _Leaf:
    p: float  # predicted probability of "luteal" for rows that land here


@dataclass(frozen=True)
class _Split:
    feature: int
    threshold: float
    left: _Leaf | _Split
    right: _Leaf | _Split  # right holds feature > threshold


def _gini(y: list[int]) -> float:
    if not y:
        return 0.0
    p = sum(y) / len(y)
    return 2 * p * (1 - p)


def _best_split(X: list[list[float]], y: list[int], feature_idxs: list[int], min_leaf: int):
    """Highest Gini-impurity gain among splits that leave both sides with >= min_leaf rows, as
    (gain, feature, threshold). None if no feature has a valid split."""
    n = len(y)
    parent = _gini(y)
    best = None
    for f in feature_idxs:
        pairs = sorted(zip((row[f] for row in X), y, strict=True), key=lambda pair: pair[0])
        values = [v for v, _ in pairs]
        labels = [lbl for _, lbl in pairs]
        left_y: list[int] = []
        for i in range(n - 1):
            left_y.append(labels[i])
            if values[i] == values[i + 1]:
                continue  # only split between distinct values
            n_left = i + 1
            n_right = n - n_left
            if n_left < min_leaf or n_right < min_leaf:
                continue
            weighted = (n_left * _gini(left_y) + n_right * _gini(labels[n_left:])) / n
            gain = parent - weighted
            if best is None or gain > best[0]:
                best = (gain, f, (values[i] + values[i + 1]) / 2)
    return best


def _build(
    X: list[list[float]],
    y: list[int],
    depth: int,
    max_depth: int,
    min_leaf: int,
    feature_subset: int,
    rng: random.Random,
) -> _Leaf | _Split:
    p = sum(y) / len(y) if y else 0.0
    if depth >= max_depth or len(y) < 2 * min_leaf or p in (0.0, 1.0):
        return _Leaf(p)
    feature_idxs = rng.sample(range(len(X[0])), min(feature_subset, len(X[0])))
    best = _best_split(X, y, feature_idxs, min_leaf)
    if best is None:
        return _Leaf(p)
    _, f, threshold = best
    left_X, left_y, right_X, right_y = [], [], [], []
    for row, label in zip(X, y, strict=True):
        if row[f] <= threshold:
            left_X.append(row)
            left_y.append(label)
        else:
            right_X.append(row)
            right_y.append(label)
    left = _build(left_X, left_y, depth + 1, max_depth, min_leaf, feature_subset, rng)
    right = _build(right_X, right_y, depth + 1, max_depth, min_leaf, feature_subset, rng)
    return _Split(f, threshold, left, right)


def _predict_one(node: _Leaf | _Split, x: list[float]) -> float:
    while isinstance(node, _Split):
        node = node.left if x[node.feature] <= node.threshold else node.right
    return node.p


def _encode(node: _Leaf | _Split) -> dict:
    if isinstance(node, _Leaf):
        return {"leaf": node.p}
    return {
        "f": node.feature,
        "t": node.threshold,
        "l": _encode(node.left),
        "r": _encode(node.right),
    }


def _decode(d: dict) -> _Leaf | _Split:
    if "leaf" in d:
        return _Leaf(d["leaf"])
    return _Split(d["f"], d["t"], _decode(d["l"]), _decode(d["r"]))


@dataclass(frozen=True)
class Forest:
    trees: list  # each a _Leaf or _Split
    max_depth: int
    min_leaf: int

    def predict_proba(self, x: list[float]) -> float:
        return sum(_predict_one(t, x) for t in self.trees) / len(self.trees)

    def to_json(self) -> str:
        """A tree structure, not participant data — still don't commit this until D15's DUA
        question is answered. See this module's docstring."""
        return json.dumps(
            {
                "trees": [_encode(t) for t in self.trees],
                "max_depth": self.max_depth,
                "min_leaf": self.min_leaf,
            }
        )

    @staticmethod
    def from_json(text: str) -> Forest:
        d = json.loads(text)
        return Forest([_decode(t) for t in d["trees"]], d["max_depth"], d["min_leaf"])


def train(
    X: list[list[float]],
    y: list[int],
    max_depth: int,
    n_trees: int = N_TREES,
    min_leaf: int = MIN_LEAF,
    feature_subset: int = FEATURE_SUBSET,
    seed: int = 0,
) -> Forest:
    """Bagged shallow decision trees: each tree trains on a bootstrap resample of rows and
    considers a random subset of features at each split (random-forest style), so trees decorrelate
    from each other despite only six features total."""
    if len(X) != len(y) or not X:
        raise ValueError("train needs at least one row, X and y the same length")
    rng = random.Random(seed)
    n = len(X)
    trees = []
    for _ in range(n_trees):
        idxs = [rng.randrange(n) for _ in range(n)]
        bag_X = [X[i] for i in idxs]
        bag_y = [y[i] for i in idxs]
        trees.append(_build(bag_X, bag_y, 0, max_depth, min_leaf, feature_subset, rng))
    return Forest(trees, max_depth, min_leaf)


def predict_days(
    records: list[DailyRecord], forest: Forest, threshold: float = 0.5
) -> dict[date, tuple[bool | None, float | None]]:
    """date -> (luteal_like or None, probability). None only when every signal is missing that
    day — same "not enough data yet" spirit as the rule detector and phase_model.py."""
    out = {}
    for day, row in deltas_by_day(records).items():
        if all(v is None for v in row.values()):
            out[day] = (None, None)
            continue
        p = forest.predict_proba(featurize(row))
        out[day] = (p >= threshold, p)
    return out
