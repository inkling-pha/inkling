"""Held-out eval of the logistic phase model: python -m evals.signals.run_phase_model

Same held-out split and metrics as the rule detector (evals/signals/run.py), so the two are
directly comparable per D15: the ML model ships only if it beats the rules on held-out people.
Trains on train only, picks L2 and the decision threshold on train only (same discipline as the
rule detector's own grid search) — the test split never feeds back into either.

v1 (fixed threshold 0.5) scored worse than the rules mainly on sensitivity (0.21 vs the rules'
0.67): a flat 0.5 threshold under-calls the minority class (33.5% of days are luteal in train).

v2 picked the threshold that maximizes balanced accuracy on train — but scoring a candidate on
the exact data it was fit on always favors less regularization (whichever model memorizes train
best "wins"), which is a bigger risk with only ~27 train people. v3 (this version) picks L2 and
the threshold by k-fold cross-validation over train *people* instead (evals/signals/cv.py, shared
with run_phase_tree.py so both models use identical folds): each candidate is scored on people it
wasn't fit on, and the final model is refit on the whole of train at whichever L2 won. Falls back
to v2's train-scoring if there are too few train people to fold meaningfully (fine for unit tests
on a couple of synthetic people; never happens on real data).

Needs your own mcPHASES download (D18). Prints aggregates only — counts, rates, a few trained
weights (not participant rows). Don't commit the printed weights into the app until D15's DUA
question (may trained weights be shipped?) is answered; see signals/phase_model.py.
"""

import json
from collections import defaultdict

from evals.signals import cv
from evals.signals.run import bootstrap, detection_lag, is_test, score, tally
from signals import mcphases_records as mr
from signals import phase_model as pm

REFERENCE = (
    "rule detector (evals/signals/run.py, 2026-11-21): "
    "test balanced accuracy 0.64 (0.55-0.73), coverage 0.61, sensitivity 0.67, specificity 0.62"
)
MIN_COVERAGE = 0.6  # same floor as the rule detector's grid search
L2_GRID = [0.1, 1.0, 10.0]
THRESHOLD_GRID = [0.25, 0.3, 0.35, 0.4, 0.45, 0.5]


def _training_rows(users: dict, labels: dict) -> tuple[list[list[float]], list[int]]:
    """Feature vector + label for every (user, day) with a ground-truth phase and some signal."""
    X, y = [], []
    for user_id, records in users.items():
        for day, row in pm.deltas_by_day(records).items():
            key = (user_id, day)
            if key not in labels or all(v is None for v in row.values()):
                continue
            X.append(pm.featurize(row))
            y.append(1 if labels[key] == "luteal" else 0)
    return X, y


def _predict_all(users: dict, model: pm.Model, threshold: float) -> dict:
    preds = {}
    for user_id, records in users.items():
        for day, (luteal_like, _prob) in pm.predict_days(records, model, threshold).items():
            preds[(user_id, day)] = luteal_like
    return preds


def _labels_for(users: dict, labels: dict) -> dict:
    return {k: v for k, v in labels.items() if k[0] in users}


def _fit(X: list, y: list, l2: float) -> pm.Model:
    return pm.train(X, y, l2=l2)


def main() -> dict:
    frame = mr.build_frame()
    labels = mr.phase_labels(frame)
    person = dict(zip(frame["user_id"], frame["id"].astype(str), strict=True))
    users = defaultdict(list)
    for r in mr.to_records(frame):
        users[r.user_id].append(r)
    split = {u: ("test" if is_test(person[u]) else "train") for u in users}
    by_split = {
        name: {u: rs for u, rs in users.items() if split[u] == name} for name in ("train", "test")
    }

    train_labels = _labels_for(by_split["train"], labels)
    train_X, train_y = _training_rows(by_split["train"], train_labels)
    best_l2, best_threshold, model, train_score, cv_info = cv.select(
        by_split["train"],
        person,
        train_labels,
        L2_GRID,
        THRESHOLD_GRID,
        _fit,
        _training_rows,
        _predict_all,
        score,
        MIN_COVERAGE,
    )

    test_preds = _predict_all(by_split["test"], model, best_threshold)
    test_labels = _labels_for(by_split["test"], labels)

    per_person: dict[str, dict[str, list[int]]] = defaultdict(dict)
    for p in {person[u] for u in by_split["test"]}:
        mine_preds = {k: v for k, v in test_preds.items() if person[k[0]] == p}
        mine_labels = {k: v for k, v in test_labels.items() if person[k[0]] == p}
        per_person[p]["all"] = tally(mine_preds, mine_labels)  # bootstrap() expects "all"

    result = {
        "people": {name: len({person[u] for u in us}) for name, us in by_split.items()},
        "train_rows": len(train_y),
        "train_luteal_share": round(sum(train_y) / len(train_y), 3) if train_y else None,
        "best_l2": best_l2,
        "best_threshold": best_threshold,
        "cv": cv_info,
        "train": train_score,
        "model_weights": dict(zip(pm.FEATURE_NAMES, model.weights, strict=True)),
        "test": score(test_preds, test_labels),
        "test_detection_lag": detection_lag(test_preds, test_labels),
        "test_bootstrap": bootstrap(per_person),
        "reference": REFERENCE,
    }
    print(json.dumps(result, indent=2, default=str))
    return result


if __name__ == "__main__":
    main()
