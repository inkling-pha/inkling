"""Held-out eval of the three-over-six rule: python -m evals.signals.run_tos

Same split and metrics as the other signals evals (run.py, run_phase_model.py, run_phase_tree.py)
so all four are directly comparable. Tunes the threshold's scale on train only (same discipline
as run.py's own grid search) — the test split never feeds back into tuning.

Needs your own mcPHASES download (D18). Prints aggregates only — counts, rates, medians.
"""

import json
from collections import defaultdict

from evals.signals.run import bootstrap, detection_lag, is_test, score, tally
from signals import mcphases_records as mr
from signals import tos

REFERENCE = (
    "detector.py (evals/signals/run.py, 2026-11-21): test balanced accuracy 0.64 (0.55-0.73), "
    "coverage 0.61, sensitivity 0.67, specificity 0.62. Logistic/forest phase models "
    "(run_phase_model.py, run_phase_tree.py): ~0.60 balanced accuracy, 0.815 coverage."
)
MIN_COVERAGE = 0.6  # same floor as the other evals' grid searches
SCALE_GRID = [0.5, 1.0, 1.5, 2.0, 2.5]


def predict(users: dict, scale: float) -> dict:
    """(user_id, date) -> True / False / None for every record."""
    out = {}
    for user_id, records in users.items():
        for day, luteal_like in tos.detect(records, threshold=tos.THRESHOLD * scale).items():
            out[(user_id, day)] = luteal_like
    return out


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

    def labels_for(user_ids):
        return {k: v for k, v in labels.items() if k[0] in user_ids}

    train_labels = labels_for(set(by_split["train"]))
    test_labels = labels_for(set(by_split["test"]))

    grid = [(scale, score(predict(by_split["train"], scale), train_labels)) for scale in SCALE_GRID]
    eligible = [g for g in grid if (g[1]["coverage"] or 0) >= MIN_COVERAGE] or grid
    best_scale, best_train = max(eligible, key=lambda g: g[1]["balanced_accuracy"])

    test_preds = predict(by_split["test"], best_scale)
    per_person: dict[str, dict[str, list[int]]] = defaultdict(dict)
    for p in {person[u] for u in by_split["test"]}:
        mine_preds = {k: v for k, v in test_preds.items() if person[k[0]] == p}
        mine_labels = {k: v for k, v in test_labels.items() if person[k[0]] == p}
        per_person[p]["all"] = tally(mine_preds, mine_labels)  # bootstrap() expects "all"

    result = {
        "people": {name: len({person[u] for u in us}) for name, us in by_split.items()},
        "best_scale": best_scale,
        "best_threshold": round(tos.THRESHOLD * best_scale, 3),
        "train": best_train,
        "test": score(test_preds, test_labels),
        "test_detection_lag": detection_lag(test_preds, test_labels),
        "test_bootstrap": bootstrap(per_person),
        "reference": REFERENCE,
    }
    print(json.dumps(result, indent=2, default=str))
    return result


if __name__ == "__main__":
    main()
