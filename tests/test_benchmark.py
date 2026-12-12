"""Regression tests for the benchmark artifact consumed by skill authors."""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "skills/skill-creator/scripts/aggregate_benchmark.py"


class BenchmarkTests(unittest.TestCase):
    def write_run(self, root, config, number, passed, time, tokens):
        run = root / "eval-2" / config / f"run-{number}"
        run.mkdir(parents=True)
        (run / "grading.json").write_text(json.dumps({
            "summary": {
                "pass_rate": passed / 4,
                "passed": passed,
                "failed": 4 - passed,
                "total": 4,
            },
            "expectations": [{"text": "valid output", "passed": passed > 0, "evidence": "fixture"}],
        }))
        (run / "timing.json").write_text(json.dumps({
            "total_duration_seconds": time,
            "total_tokens": tokens,
        }))

    def test_cli_reports_effect_of_skill_in_both_supported_layouts(self):
        for legacy in (False, True):
            with self.subTest(legacy=legacy), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                runs = root / "runs" if legacy else root
                self.write_run(runs, "with_skill", 1, 4, 10, 100)
                self.write_run(runs, "with_skill", 2, 2, 14, 140)
                self.write_run(runs, "without_skill", 1, 1, 6, 60)
                self.write_run(runs, "without_skill", 2, 1, 6, 60)

                completed = subprocess.run(
                    [sys.executable, str(SCRIPT), str(root), "--skill-name", "example"],
                    capture_output=True, text=True, check=False,
                )
                self.assertEqual(completed.returncode, 0, completed.stderr)
                result = json.loads((root / "benchmark.json").read_text())
                self.assertEqual(result["metadata"]["evals_run"], [2])
                self.assertEqual(len(result["runs"]), 4)
                summary = result["run_summary"]
                self.assertEqual(summary["with_skill"]["pass_rate"], {
                    "mean": 0.75, "stddev": 0.3536, "min": 0.5, "max": 1.0,
                })
                self.assertEqual(summary["delta"], {
                    "pass_rate": "+0.50", "time_seconds": "+6.0", "tokens": "+60",
                })
                self.assertEqual(result["runs"][0]["expectations"][0]["evidence"], "fixture")
                self.assertIn("| Pass Rate | 75% ± 35% | 25% ± 0% | +0.50 |",
                              (root / "benchmark.md").read_text())

    def test_version_comparison_keeps_the_labels_and_signed_tradeoffs(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.write_run(root, "new_skill", 1, passed=2, time=18, tokens=80)
            self.write_run(root, "old_skill", 1, passed=3, time=10, tokens=100)

            subprocess.run(
                [sys.executable, str(SCRIPT), str(root)],
                capture_output=True, text=True, check=True,
            )

            result = json.loads((root / "benchmark.json").read_text())
            self.assertEqual(
                {run["configuration"]: run["result"]["pass_rate"] for run in result["runs"]},
                {"new_skill": 0.5, "old_skill": 0.75},
            )
            self.assertEqual(result["run_summary"]["delta"], {
                "pass_rate": "-0.25", "time_seconds": "+8.0", "tokens": "-20",
            })

            report = (root / "benchmark.md").read_text()
            self.assertIn("| Metric | New Skill | Old Skill | Delta |", report)
            self.assertIn("| Pass Rate | 50% ± 0% | 75% ± 0% | -0.25 |", report)
            self.assertIn("| Time | 18.0s ± 0.0s | 10.0s ± 0.0s | +8.0s |", report)
            self.assertIn("| Tokens | 80 ± 0 | 100 ± 0 | -20 |", report)

    def test_incomplete_run_is_not_included_in_reported_results(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.write_run(root, "with_skill", 1, 4, 10, 100)
            (root / "eval-2" / "with_skill" / "run-2").mkdir()

            completed = subprocess.run(
                [sys.executable, str(SCRIPT), str(root)],
                capture_output=True, text=True, check=True,
            )
            result = json.loads((root / "benchmark.json").read_text())
            self.assertEqual([run["run_number"] for run in result["runs"]], [1])
            self.assertIn("grading.json not found", completed.stdout)

    def test_missing_directory_fails_without_writing_artifacts(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "not-found"
            completed = subprocess.run(
                [sys.executable, str(SCRIPT), str(root)],
                capture_output=True, text=True, check=False,
            )
            self.assertNotEqual(completed.returncode, 0)
            self.assertIn("Directory not found", completed.stdout)
            self.assertFalse(root.exists())


if __name__ == "__main__":
    unittest.main()
