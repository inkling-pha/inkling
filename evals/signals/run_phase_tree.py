"""Held-out eval of the random-forest phase model: python -m evals.signals.run_phase_tree

Same split, metrics, and D15 bar as the logistic phase model's eval (run_phase_model.py) and the
rule detector (run.py): the ML model ships only if it beats the rules on held-out people. Picks
max_depth and the decision threshold by the same person-level k-fold CV as run_phase_model.py
(evals/signals/cv.py, same CV_SALT) — both models' searches use identical folds, so this result
is directly comparable to run_phase_model.py's, not just to the rule detector's.

Needs your own mcPHASES download (D18). Prints aggregates only — counts, rates, a few trained
weights (not participant rows). Don't commit the printed forest into the app until D15's DUA
question (may trained weights be shipped?) is answered; see signals/phase_tree.py.
"""

import json
from collections import defaultdict

from evals.signals import cv
from evals.signals.run import bootstrap, detection_lag, is_test, score, tally
from evals.signals.run_phase_model import REFERENCE, _labels_for, _training_rows
from signals import mcphases_records as mr
from signals import phase_tree as pt

MIN_COVERAGE = 0.6  # same floor as the rule detector's and logistic eval's grid search
THRESHOLD_GRID = [0.25, 0.3, 0.35, 0.4, 0.45, 0.5]


def _fit(X: list, y: list, max_depth: int) -> pt.Forest:
    return pt.train(X, y, max_depth=max_depth)


def _predict_all(users: dict, forest: pt.Forest, threshold: float) -> dict:
    preds = {}
    for user_id, records in users.items():
        for day, (luteal_like, _prob) in pt.predict_days(records, forest, threshold).items():
            preds[(user_id, day)] = luteal_like
    return preds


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
    best_depth, best_threshold, forest, train_score, cv_info = cv.select(
        by_split["train"],
        person,
        train_labels,
        pt.MAX_DEPTH_GRID,
        THRESHOLD_GRID,
        _fit,
        _training_rows,
        _predict_all,
        score,
        MIN_COVERAGE,
    )

    test_preds = _predict_all(by_split["test"], forest, best_threshold)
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
        "best_max_depth": best_depth,
        "best_threshold": best_threshold,
        "cv": cv_info,
        "train": train_score,
        "test": score(test_preds, test_labels),
        "test_detection_lag": detection_lag(test_preds, test_labels),
        "test_bootstrap": bootstrap(per_person),
        "reference": REFERENCE,
        "logistic_reference": "evals.signals.run_phase_model, same folds — compare cv/test here",
    }
    print(json.dumps(result, indent=2, default=str))
    return result


if __name__ == "__main__":
    main()
