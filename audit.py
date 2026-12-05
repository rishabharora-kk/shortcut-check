"""Score labelled pairs of predictions from a background-change test."""

import argparse
import csv
import json
from collections.abc import Iterable
from pathlib import Path


COLUMNS = ("case_id", "expected", "original_prediction", "swapped_prediction")


def score_pairs(rows: Iterable[tuple[str, str, str]]) -> dict[str, float]:
    """Return accuracy on each side of the pair and prediction flip rate."""
    total = original_correct = swapped_correct = flips = 0
    for expected, original, swapped in rows:
        total += 1
        original_correct += original == expected
        swapped_correct += swapped == expected
        flips += original != swapped
    if total == 0:
        raise ValueError("At least one prediction pair is required.")
    return {
        "original_accuracy": original_correct / total,
        "swapped_accuracy": swapped_correct / total,
        "flip_rate": flips / total,
    }


def read_pairs(path: Path) -> list[dict[str, str]]:
    """Read unique cases. Additional CSV columns are allowed."""
    with path.open(encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file, strict=True)
        fields = reader.fieldnames or []
        if len(fields) != len(set(fields)) or not set(COLUMNS).issubset(fields):
            raise ValueError(f"CSV must have unique headers including {', '.join(COLUMNS)}.")

        rows = []
        seen = set()
        for row in reader:
            if None in row or None in row.values():
                raise ValueError(f"CSV row ending at line {reader.line_num} has the wrong number of fields.")
            pair = {column: row[column].strip() for column in COLUMNS}
            if not all(pair.values()):
                raise ValueError(f"CSV row ending at line {reader.line_num} has an empty required field.")
            case_id = pair["case_id"]
            if case_id in seen:
                raise ValueError(f"Duplicate case ID at line {reader.line_num}: {case_id}")
            seen.add(case_id)
            rows.append(pair)
    return rows


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("predictions", type=Path, help="labelled paired predictions CSV")
    parser.add_argument("--max-flip-rate", type=float, default=1.0, help="return 1 above this rate, from 0 to 1")
    parser.add_argument("--min-swapped-accuracy", type=float, default=0.0, help="return 1 below this accuracy, from 0 to 1")
    args = parser.parse_args()
    if not 0 <= args.max_flip_rate <= 1:
        parser.error("--max-flip-rate must be between 0 and 1.")
    if not 0 <= args.min_swapped_accuracy <= 1:
        parser.error("--min-swapped-accuracy must be between 0 and 1.")

    try:
        rows = read_pairs(args.predictions)
        metrics = score_pairs(
            (row["expected"], row["original_prediction"], row["swapped_prediction"])
            for row in rows
        )
    except (OSError, ValueError, csv.Error) as error:
        parser.error(str(error))

    failures = [
        row for row in rows
        if row["expected"] != row["original_prediction"] or row["expected"] != row["swapped_prediction"]
    ]
    correct_to_wrong = sum(row["expected"] == row["original_prediction"] for row in failures)
    report = {"test_pairs": len(rows), **metrics, "correct_to_wrong": correct_to_wrong, "failures": failures}
    print(json.dumps(report, indent=2))
    return int(metrics["flip_rate"] > args.max_flip_rate or metrics["swapped_accuracy"] < args.min_swapped_accuracy)


if __name__ == "__main__":
    raise SystemExit(main())
