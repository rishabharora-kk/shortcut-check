"""Verify recorded research protocols, reviews, and evidence against Git."""

import argparse
import hashlib
import json
import math
import operator
from pathlib import Path, PurePosixPath
import re
import subprocess


COMPARISONS = {">=": operator.ge, "<=": operator.le, "==": operator.eq}


def git(root, *args):
    return subprocess.run(["git", *args], cwd=root, capture_output=True, check=False)


def object_fields(entries):
    fields = dict(entries)
    if len(fields) != len(entries):
        raise ValueError("duplicate JSON keys")
    return fields


def invalid_constant(value):
    raise ValueError(f"{value} is not a JSON number")


def read_object(content, name):
    try:
        obj = json.loads(content, object_pairs_hook=object_fields, parse_constant=invalid_constant)
    except ValueError as error:
        raise ValueError(f"invalid {name}: {error}") from error
    if not isinstance(obj, dict):
        raise ValueError(f"{name} must be a JSON object")
    return obj


def nonempty_text(value):
    return isinstance(value, str) and bool(value.strip())


def finite_number(value):
    return type(value) is int or (type(value) is float and math.isfinite(value))


def identifier(value, digits):
    return isinstance(value, str) and re.fullmatch(r"[0-9a-f]+", value) and len(value) == digits


def validate_protocol(protocol):
    if protocol.get("stage") not in ("exploratory", "confirmatory"):
        raise ValueError("protocol stage must be exploratory or confirmatory")
    if not nonempty_text(protocol.get("question")):
        raise ValueError("protocol question must be nonempty")
    checks = protocol.get("checks")
    if not isinstance(checks, dict) or not checks:
        raise ValueError("protocol checks must be a nonempty JSON object")
    for metric, check in checks.items():
        if (
            not nonempty_text(metric)
            or not isinstance(check, dict)
            or check.get("op") not in tuple(COMPARISONS)
            or not finite_number(check.get("value"))
        ):
            raise ValueError(f"protocol check {metric!r} needs an operator and a finite number")


def validate_review(review, checks):
    if not identifier(review.get("protocol_commit"), 40):
        raise ValueError("review protocol_commit must be a full lowercase Git SHA1")
    builder, reviewer = review.get("builder"), review.get("reviewer")
    if not nonempty_text(builder) or not nonempty_text(reviewer):
        raise ValueError("review builder and reviewer must be nonempty")
    if builder.strip().casefold() == reviewer.strip().casefold():
        raise ValueError("review builder and reviewer must be different")
    if review.get("decision") not in ("advance", "revise", "stop"):
        raise ValueError("review decision must be advance, revise, or stop")
    if not nonempty_text(review.get("notes")):
        raise ValueError("review notes must be nonempty")
    metrics = review.get("metrics")
    if not isinstance(metrics, dict) or not checks.keys() <= metrics.keys():
        raise ValueError("review metrics must include all checked metrics")
    for metric, value in metrics.items():
        if not finite_number(value):
            raise ValueError(f"review metric {metric!r} must be a finite number")
    evidence = review.get("evidence")
    if not isinstance(evidence, dict) or not evidence:
        raise ValueError("review evidence must be a nonempty JSON object")
    for path, digest in evidence.items():
        if not identifier(digest, 64):
            raise ValueError(f"evidence {path!r} must have a lowercase SHA256 hash")


def frozen_protocol(root, path, commit, current):
    kind = git(root, "cat-file", "-t", commit)
    if kind.returncode or kind.stdout.strip() != b"commit":
        raise ValueError("protocol_commit does not name a Git commit")
    if git(root, "merge-base", "--is-ancestor", commit, "HEAD").returncode:
        raise ValueError("protocol_commit is not an ancestor of HEAD")
    historical = git(root, "show", f"{commit}:{path}")
    if historical.returncode:
        raise ValueError("protocol.json is missing from protocol_commit")
    frozen = read_object(historical.stdout, "protocol.json at protocol_commit")
    if json.dumps(frozen, sort_keys=True) != json.dumps(current, sort_keys=True):
        raise ValueError("current protocol differs from protocol_commit")

    method = PurePosixPath(path).with_name("method.md")
    historical_method = git(root, "show", f"{commit}:{method}")
    current_method = root / method
    if current_method.exists() or historical_method.returncode == 0:
        if historical_method.returncode or not current_method.is_file():
            raise ValueError("method.md differs from protocol_commit")
        if historical_method.stdout != current_method.read_bytes().replace(b"\r\n", b"\n"):
            raise ValueError("method.md differs from protocol_commit")


def verify_evidence(root, path, digest, protocol_commit=None):
    relative = PurePosixPath(path)
    if not relative.parts or relative.is_absolute() or ".." in relative.parts or any(
        char in path for char in ("\\", ":", "\0")
    ):
        raise ValueError(f"evidence path must be Git-root-relative: {path!r}")
    resolved = (root / relative).resolve()
    if not resolved.is_relative_to(root) or not resolved.is_file():
        raise ValueError(f"evidence must resolve to a file inside the repository: {path!r}")
    if protocol_commit:
        if git(root, "cat-file", "-e", f"{protocol_commit}:{relative}").returncode == 0:
            raise ValueError(f"confirmatory evidence already exists at protocol_commit: {path!r}")
        kind = git(root, "cat-file", "-t", f"HEAD:{relative}")
        if kind.returncode or kind.stdout.strip() != b"blob":
            raise ValueError(f"confirmatory evidence must be committed in HEAD: {path!r}")
    with resolved.open("rb") as file:
        actual = hashlib.file_digest(file, "sha256").hexdigest()
    if actual != digest:
        raise ValueError(f"evidence SHA256 does not match: {path!r}")
    committed = git(root, "show", f"HEAD:{relative}")
    if committed.returncode or hashlib.sha256(committed.stdout).hexdigest() != digest:
        raise ValueError(f"review evidence must match the committed bytes in HEAD: {path!r}")


def verify_unit(root, unit):
    protocol_path = unit / "protocol.json"
    if not protocol_path.is_file():
        raise ValueError("review.json has no protocol.json")
    protocol = read_object(protocol_path.read_bytes(), "protocol.json")
    validate_protocol(protocol)
    review_path = unit / "review.json"
    if not review_path.exists() and not review_path.is_symlink():
        return "PENDING", "awaiting review.json"

    review = read_object(review_path.read_bytes(), "review.json")
    checks = protocol["checks"]
    validate_review(review, checks)
    commit = review["protocol_commit"]
    frozen_protocol(root, protocol_path.relative_to(root).as_posix(), commit, protocol)
    evidence_commit = commit if protocol["stage"] == "confirmatory" else None
    for path, digest in review["evidence"].items():
        verify_evidence(root, path, digest, evidence_commit)

    failed = []
    for metric, check in checks.items():
        actual = review["metrics"][metric]
        op, expected = check["op"], check["value"]
        if not COMPARISONS[op](actual, expected):
            failed.append(f"{metric}: {actual} {op} {expected}")
    if review["decision"] == "advance" and failed:
        raise ValueError(f"advance requires all checks to pass ({'; '.join(failed)})")
    return "PASS", review["decision"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parent)
    args = parser.parse_args()
    try:
        root = args.root.resolve()
        git_root = git(root, "rev-parse", "--show-prefix")
    except (OSError, RuntimeError) as error:
        print(f"FAIL {args.root}: {error}")
        return 1
    if git_root.returncode or git_root.stdout.strip():
        print(f"FAIL {root}: expected a Git repository root")
        return 1

    records = root / "research" / "units"
    units = {record.parent for name in ("protocol.json", "review.json") for record in records.glob(f"*/{name}")}
    result = 0
    for unit in sorted(units):
        try:
            status, detail = verify_unit(root, unit)
        except (OSError, ValueError, RuntimeError) as error:
            status, detail = "FAIL", str(error)
            result = 1
        print(f"{status} {unit.relative_to(root).as_posix()} ({detail})")
    return result


if __name__ == "__main__":
    raise SystemExit(main())
