import csv
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from audit import COLUMNS, read_pairs


class AuditTest(unittest.TestCase):
    def test_report_counts_stable_wrong_pairs_and_checks_flip_threshold(self):
        with tempfile.TemporaryDirectory() as directory:
            predictions = Path(directory) / "pairs.csv"
            with predictions.open("w", encoding="utf-8", newline="") as file:
                csv.writer(file).writerows([
                    (*COLUMNS, "ignored"),
                    ("changed", "bottle", "bottle", "can", "note"),
                    ("stable-correct", "can", "can", "can", "note"),
                    ("stable-wrong", "bottle", "can", "can", "note"),
                    ("recovered", "can", "bottle", "can", "note"),
                ])

            audit_script = Path(__file__).resolve().parents[1] / "audit.py"
            command = [sys.executable, str(audit_script), str(predictions), "--max-flip-rate"]
            allowed = subprocess.run([*command, "0.5"], capture_output=True, text=True)
            exceeded = subprocess.run([*command, "0.49"], capture_output=True, text=True)
            inaccurate = subprocess.run(
                [*command, "0.5", "--min-swapped-accuracy", "0.51"], capture_output=True, text=True
            )
            self.assertEqual(allowed.returncode, 0, allowed.stderr)
            self.assertEqual(exceeded.returncode, 1, exceeded.stderr)
            self.assertEqual(inaccurate.returncode, 1, inaccurate.stderr)
            result = json.loads(exceeded.stdout)
            self.assertEqual(result["test_pairs"], 4)
            self.assertEqual(result["original_accuracy"], 0.5)
            self.assertEqual(result["swapped_accuracy"], 0.5)
            self.assertEqual(result["flip_rate"], 0.5)
            self.assertEqual(result["correct_to_wrong"], 1)
            self.assertEqual([row["case_id"] for row in result["failures"]], ["changed", "stable-wrong", "recovered"])

    def test_rejects_duplicate_case_ids(self):
        with tempfile.TemporaryDirectory() as directory:
            predictions = Path(directory) / "pairs.csv"
            predictions.write_text(
                ",".join(COLUMNS) + "\nsame,can,can,can\nsame,bottle,bottle,can\n", encoding="utf-8"
            )
            with self.assertRaisesRegex(ValueError, "Duplicate case ID at line 3"):
                read_pairs(predictions)
