"""Exercise HTML reports for description optimization from the CLI."""

import json
from pathlib import Path
import subprocess
import sys
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / "skills/skill-creator/scripts/generate_report.py"


class DescriptionReportTests(unittest.TestCase):
    def render_report(self, test_results):
        train_query = {
            "query": "Summarize meeting notes", "should_trigger": True,
            "pass": True, "runs": 1, "triggers": 1,
        }
        data = {
            "original_description": "Original description",
            "best_description": "Meeting-notes candidate",
            "best_score": "0/1" if test_results else "1/1",
            "best_test_score": "0/1" if test_results else None,
            "holdout": 0.4 if test_results else 0,
            "iterations_run": 1,
            "train_size": 1,
            "test_size": len(test_results or []),
            "history": [{
                "iteration": 1,
                "description": "Meeting-notes candidate",
                "train_passed": 1,
                "train_total": 1,
                "train_results": [train_query],
                "test_passed": 0 if test_results else None,
                "test_total": len(test_results) if test_results else None,
                "test_results": test_results,
            }],
        }
        completed = subprocess.run(
            [sys.executable, str(SCRIPT), "-"],
            input=json.dumps(data), capture_output=True, text=True, check=False,
        )
        self.assertEqual(completed.returncode, 0, completed.stderr)
        return completed.stdout

    def test_train_only_report_marks_test_score_unavailable(self):
        report = self.render_report(None)
        self.assertIn("Meeting-notes candidate", report)
        self.assertIn("Summarize meeting notes", report)
        self.assertIn("1/1 (train)", report)
        self.assertIn('<td><span class="score score-good">1/1</span></td>', report)
        self.assertIn("<td>—</td>", report)
        self.assertNotIn(">0/0<", report)

    def test_held_out_zero_score_is_reported_as_a_measured_failure(self):
        report = self.render_report([{
            "query": "Open a spreadsheet", "should_trigger": False,
            "pass": False, "runs": 2, "triggers": 2,
        }])
        self.assertIn("Open a spreadsheet", report)
        self.assertIn("0/1 (test)", report)
        self.assertIn('<td><span class="score score-bad">0/2</span></td>', report)
        self.assertNotIn("<td>—</td>", report)
