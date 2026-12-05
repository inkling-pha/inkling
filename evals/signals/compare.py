"""Side-by-side comparison of all four signals evals: python -m evals.signals.compare

Runs each eval's main() in turn (needs your own mcPHASES download, D18 — each prints its own
full JSON first, same as running it alone) and pulls out the numbers this project has been
comparing them on throughout: balanced accuracy (with its 95% CI), sensitivity, specificity,
coverage, share of luteal runs detected, and median detection lag. Doesn't re-derive anything —
just reads what each eval's own score()/detection_lag()/bootstrap() already computed, since all
four share that scoring code (evals/signals/run.py) and the same held-out split.

Per D15: the rule detector (evals/signals/run.py) is the bar the others need to clear.
"""

from evals.signals import run, run_phase_model, run_phase_tree, run_tos

MODELS = [
    ("rule detector", run),
    ("logistic", run_phase_model),
    ("random forest", run_phase_tree),
    ("three-over-six", run_tos),
]

HEADER = ("model", "bal_acc (95% CI)", "sens", "spec", "coverage", "detected", "lag_days")


def _row(name: str, result: dict) -> tuple:
    test = result["test"]
    lag = result["test_detection_lag"]
    ci = result.get("test_bootstrap", {}).get("balanced_accuracy_95ci", {}).get("all")
    acc = test["balanced_accuracy"]
    bal_acc = f"{acc} ({ci[0]}-{ci[1]})" if ci else str(acc)
    return (
        name,
        bal_acc,
        str(test["sensitivity"]),
        str(test["specificity"]),
        str(test["coverage"]),
        str(lag["share_detected"]),
        str(lag["median_lag_days"]),
    )


def _print_table(rows: list[tuple]) -> None:
    widths = [max(len(r[i]) for r in (HEADER, *rows)) for i in range(len(HEADER))]
    for row in (HEADER, *rows):
        print("  ".join(cell.ljust(w) for cell, w in zip(row, widths, strict=True)))


def main() -> list[tuple]:
    rows = []
    for name, module in MODELS:
        print(f"\n=== {name} ===")
        rows.append(_row(name, module.main()))
    print("\n=== comparison ===")
    _print_table(rows)
    return rows


if __name__ == "__main__":
    main()
