"""k-fold CV over people, shared by the phase-model evals (phase_model, phase_tree) that pick a
model hyperparameter and a decision threshold without scoring a candidate on the exact data it
was fit on — which always favors an under-regularized/overfit candidate. Factored out once a
second model (phase_tree) needed the same fold logic as phase_model's eval, so both searches use
identical folds and are directly comparable.
"""

import hashlib
from collections import defaultdict

CV_FOLDS = 5
CV_SALT = "inkling-phase-model-cv-v1"  # changing it changes which fold each person lands in


def fold(participant: str, k: int) -> int:
    digest = hashlib.sha256(f"{CV_SALT}:{participant}".encode()).hexdigest()
    return int(digest[:8], 16) % k


def select(
    train_users: dict,
    person: dict,
    train_labels: dict,
    model_grid: list,
    threshold_grid: list,
    fit,
    training_rows,
    predict_all,
    score,
    min_coverage: float,
    k_folds: int = CV_FOLDS,
):
    """Picks (model_param, threshold) by mean held-out balanced accuracy across folds, among
    combos with mean coverage >= min_coverage (else highest balanced accuracy regardless). Folds
    are by person (a person's rounds never split across folds), so each candidate is scored on
    people it wasn't fit on. Falls back to scoring each candidate on the whole of train when
    there are too few distinct people to fold meaningfully (k < 2) — only test fixtures hit this;
    real mcPHASES train splits have enough people.

    fit(X, y, model_param) -> model
    training_rows(users, labels) -> (X, y), same shape phase_model._training_rows returns
    predict_all(users, model, threshold) -> {(user_id, date): bool}
    score(preds, labels) -> dict with "balanced_accuracy" and "coverage"

    Returns (model_param, threshold, model, train_score, cv_info_or_None). `model` is always
    refit on the whole of train at the chosen model_param — the folds are only used to choose.
    """
    people = sorted({person[u] for u in train_users})
    k = min(k_folds, len(people))
    candidates = []  # (model_param, threshold, mean_balanced_accuracy, mean_coverage)
    cv_info = None
    all_X, all_y = training_rows(train_users, train_labels)

    if k < 2:
        for mp in model_grid:
            model = fit(all_X, all_y, mp)
            for threshold in threshold_grid:
                s = score(predict_all(train_users, model, threshold), train_labels)
                candidates.append((mp, threshold, s["balanced_accuracy"], s["coverage"] or 0))
    else:
        fold_of = {p: fold(p, k) for p in people}
        for mp in model_grid:
            per_threshold = defaultdict(list)
            for i in range(k):
                held_people = {p for p in people if fold_of[p] == i}
                held = {u: rs for u, rs in train_users.items() if person[u] in held_people}
                rest = {u: rs for u, rs in train_users.items() if person[u] not in held_people}
                rest_labels = {key: v for key, v in train_labels.items() if key[0] in rest}
                rest_X, rest_y = training_rows(rest, rest_labels)
                if not rest_X or not held:
                    continue
                model = fit(rest_X, rest_y, mp)
                held_labels = {key: v for key, v in train_labels.items() if key[0] in held}
                for threshold in threshold_grid:
                    s = score(predict_all(held, model, threshold), held_labels)
                    per_threshold[threshold].append(s)
            for threshold, scores_list in per_threshold.items():
                # NaN balanced_accuracy (an all-one-class fold) is excluded, not averaged in
                bas = [s["balanced_accuracy"] for s in scores_list]
                ba_vals = [b for b in bas if b == b]
                if not ba_vals:
                    continue
                cov_vals = [s["coverage"] or 0 for s in scores_list]
                candidates.append(
                    (mp, threshold, sum(ba_vals) / len(ba_vals), sum(cov_vals) / len(cov_vals))
                )
        cv_info = {"folds": k}

    eligible = [c for c in candidates if c[3] >= min_coverage] or candidates
    model_param, threshold, cv_ba, cv_cov = max(eligible, key=lambda c: c[2])
    model = fit(all_X, all_y, model_param)  # final fit on all of train, not just the folds
    train_score = score(predict_all(train_users, model, threshold), train_labels)
    if cv_info is not None:
        cv_info["balanced_accuracy"] = round(cv_ba, 3)
        cv_info["coverage"] = round(cv_cov, 3)
    return model_param, threshold, model, train_score, cv_info
