import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


class ResearchGateTest(unittest.TestCase):
    def test_frozen_review_and_rejected_regressions(self):
        script = Path(__file__).resolve().parents[1] / "research_gate.py"
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)

            def git(*arguments):
                return subprocess.check_output(["git", *arguments], cwd=root, text=True).strip()

            def write(path, value):
                path.write_text(json.dumps(value), encoding="utf-8")

            def gate(code, detail):
                result = subprocess.run(
                    [sys.executable, str(script), "--root", str(root)], capture_output=True, text=True
                )
                self.assertEqual(result.returncode, code, result.stdout + result.stderr)
                self.assertIn(detail, result.stdout)

            git("init", "-q")
            git("config", "user.name", "Research Gate Test")
            git("config", "user.email", "research-gate@example.invalid")
            git("config", "core.autocrlf", "false")
            unit = root / "research" / "units" / "001"
            unit.mkdir(parents=True)
            protocol = unit / "protocol.json"
            method = unit / "method.md"
            review = unit / "review.json"
            specification = {"stage": "confirmatory", "question": "Does it pass?", "checks": {"n": {"op": ">=", "value": 2}}}
            write(protocol, specification)
            method.write_bytes(b"Use sample B.\n")
            git("add", ".")
            git("commit", "-qm", "Freeze protocol")
            frozen = git("rev-parse", "HEAD")
            gate(0, "PENDING")

            artifact = unit / "result.txt"
            artifact.write_bytes(b"Observed two outcomes.")
            evidence = {artifact.relative_to(root).as_posix(): hashlib.sha256(artifact.read_bytes()).hexdigest()}
            git("add", str(artifact))
            git("commit", "-qm", "Record observed data")
            evidence_commit = git("rev-parse", "HEAD")
            result = {
                "protocol_commit": frozen, "builder": "worker", "reviewer": "reviewer", "notes": "Independent check.",
                "decision": "advance", "metrics": {"n": 2}, "evidence": evidence,
            }
            write(review, result)
            gate(0, "(advance)")

            write(review, {**result, "reviewer": "Worker"})
            gate(1, "builder and reviewer must be different")
            write(review, {**result, "protocol_commit": evidence_commit})
            gate(1, "confirmatory evidence already exists at protocol_commit")
            write(review, {**result, "metrics": {"n": 1}})
            gate(1, "advance requires all checks to pass")
            write(review, {**result, "metrics": {"n": 1}, "decision": "stop"})
            gate(0, "(stop)")
            write(review, result)
            write(protocol, {**specification, "question": "Changed after evidence."})
            gate(1, "current protocol differs")
            write(protocol, specification)
            method.write_bytes(b"Use sample A.\n")
            gate(1, "method.md differs")
            method.write_bytes(b"Use sample B.\n")
            artifact.write_bytes(b"Edited data.")
            gate(1, "evidence SHA256 does not match")
