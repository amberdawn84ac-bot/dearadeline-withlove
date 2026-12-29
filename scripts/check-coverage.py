"""Enforce observed, explicit coverage floors; missing/empty reports fail closed."""
import json
import sys
from pathlib import Path

FLOORS = {
    "brain": {"lines": 65.0, "branches": 54.2},
    "core": {"lines": 99.0, "branches": 100.0, "functions": 100.0, "statements": 99.0},
    "ui": {"lines": 34.1, "branches": 30.8, "functions": 29.9, "statements": 33.9},
}

def check(scope, report):
    if scope == "brain":
        if not report["meta"]["branch_coverage"]:
            raise ValueError("Backend coverage must measure branches")
        t = report["totals"]
        counts = {
            "lines": (t["covered_lines"], t["num_statements"]),
            "branches": (t["covered_branches"], t["num_branches"]),
        }
    else:
        counts = {
            metric: (report["total"][metric]["covered"], report["total"][metric]["total"])
            for metric in FLOORS[scope]
        }
    failures = []
    for metric, minimum in FLOORS[scope].items():
        covered, total = counts[metric]
        if not 0 <= covered <= total or total == 0:
            raise ValueError(f"Invalid or empty {scope} {metric} counts")
        observed = 100 * covered / total
        print(f"{scope}: {metric}: {observed:.2f}% ({covered}/{total}), floor {minimum:.1f}%")
        if observed + 1e-9 < minimum:
            failures.append(metric)
    if failures:
        raise ValueError(f"{scope} coverage regressed: {', '.join(failures)}")

if __name__ == "__main__":
    scope, path = sys.argv[1:]
    check(scope, json.loads(Path(path).read_text()))
