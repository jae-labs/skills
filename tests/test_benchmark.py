"""Regression tests for the benchmark artifact consumed by skill authors."""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "skills/skill-creator/scripts/aggregate_benchmark.py"


class BenchmarkTests(unittest.TestCase):
    def write_run(self, root, config, number, passed, time, tokens, eval_id=2):
        run = root / f"eval-{eval_id}" / config / f"run-{number}"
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
                self.assertEqual(result["metadata"]["runs_per_configuration"], 2)
                self.assertEqual(len(result["runs"]), 4)
                summary = result["run_summary"]
                self.assertEqual(summary["with_skill"]["pass_rate"], {
                    "mean": 0.75, "stddev": 0.3536, "min": 0.5, "max": 1.0,
                })
                self.assertEqual(summary["delta"], {
                    "pass_rate": "+0.50", "time_seconds": "+6.0", "tokens": "+60",
                })
                self.assertEqual(result["runs"][0]["expectations"][0]["evidence"], "fixture")
                markdown = (root / "benchmark.md").read_text()
                self.assertIn("**Evals**: 2 (2 runs each per configuration)", markdown)
                self.assertIn("| Pass Rate | 75% ± 35% | 25% ± 0% | +0.50 |", markdown)

    def test_cli_preserves_the_evaluation_name_for_each_repeated_run(self):
        for legacy in (False, True):
            with self.subTest(legacy=legacy), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                runs = root / "runs" if legacy else root
                for config in ("with_skill", "without_skill"):
                    for run_number in (1, 2):
                        self.write_run(runs, config, run_number, 4, 10, 100)
                (runs / "eval-2" / "eval_metadata.json").write_text(json.dumps({
                    "eval_id": 2,
                    "eval_name": "Quarterly balance comparison",
                }))
                self.write_run(runs, "with_skill", 1, 4, 10, 100, eval_id=3)
                (runs / "eval-3" / "eval_metadata.json").write_text(json.dumps({
                    "eval_id": 3,
                    "eval_name": "   ",
                }))

                completed = subprocess.run(
                    [sys.executable, str(SCRIPT), str(root)],
                    capture_output=True, text=True, check=False,
                )
                self.assertEqual(completed.returncode, 0, completed.stderr)
                result = json.loads((root / "benchmark.json").read_text())
                named = [run for run in result["runs"] if run["eval_id"] == 2]
                self.assertEqual(len(named), 4)
                for run in named:
                    self.assertEqual(run.get("eval_name"), "Quarterly balance comparison")
                unnamed = [run for run in result["runs"] if run["eval_id"] == 3]
                self.assertEqual(len(unnamed), 1)
                self.assertNotIn("eval_name", unnamed[0])

    def test_cli_orders_numbered_repetitions_within_each_configuration(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.write_run(root, "without_skill", 1, 1, 6, 60, eval_id=1)
            for run_number in (2, 10, 3):
                self.write_run(root, "with_skill", run_number, 4, 10, 100)
            self.write_run(root, "without_skill", 1, 1, 6, 60)
            self.write_run(root, "tuned", 1, 3, 8, 80)

            completed = subprocess.run(
                [sys.executable, str(SCRIPT), str(root)],
                capture_output=True, text=True, check=False,
            )
            self.assertEqual(completed.returncode, 0, completed.stderr)
            result = json.loads((root / "benchmark.json").read_text())
            eval_runs = [run for run in result["runs"] if run["eval_id"] == 2]
            self.assertEqual(
                [run["run_number"] for run in eval_runs if run["configuration"] == "with_skill"],
                [2, 3, 10],
            )
            self.assertEqual({run["configuration"] for run in eval_runs},
                             {"with_skill", "without_skill", "tuned"})
            self.assertEqual(result["run_summary"]["tuned"]["pass_rate"]["mean"], 0.75)

    def test_cli_reports_primary_minus_baseline_regardless_of_discovery_order(self):
        for primary, baseline in (("with_skill", "without_skill"), ("new_skill", "old_skill")):
            for baseline_first in (False, True):
                with self.subTest(primary=primary, baseline_first=baseline_first), tempfile.TemporaryDirectory() as tmp:
                    root = Path(tmp)
                    first = baseline if baseline_first else primary
                    # Discover one configuration first without adding an unmatched completed run.
                    (root / "eval-1" / first / "run-1").mkdir(parents=True)
                    self.write_run(root, primary, 1, 4, 12, 120, eval_id=2)
                    self.write_run(root, baseline, 1, 1, 6, 60, eval_id=2)

                    completed = subprocess.run(
                        [sys.executable, str(SCRIPT), str(root)],
                        capture_output=True, text=True, check=False,
                    )
                    self.assertEqual(completed.returncode, 0, completed.stderr)
                    result = json.loads((root / "benchmark.json").read_text())
                    self.assertEqual(result["runs"][0]["configuration"], first)
                    self.assertEqual(result["run_summary"]["delta"], {
                        "pass_rate": "+0.75", "time_seconds": "+6.0", "tokens": "+60",
                    })
                    markdown = (root / "benchmark.md").read_text()
                    primary_label = primary.replace("_", " ").title()
                    baseline_label = baseline.replace("_", " ").title()
                    self.assertIn(f"| Metric | {primary_label} | {baseline_label} | Delta |", markdown)
                    self.assertIn("| Pass Rate | 100% ± 0% | 25% ± 0% | +0.75 |", markdown)

    def test_cli_reports_no_common_run_count_for_uneven_or_missing_pairs(self):
        cases = [
            ("uneven", [(2, "with_skill", 1), (2, "with_skill", 2), (2, "without_skill", 1)]),
            ("missing pairs", [(2, "with_skill", 1), (5, "without_skill", 1)]),
        ]
        for label, runs in cases:
            with self.subTest(case=label), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                for eval_id, config, number in runs:
                    self.write_run(root, config, number, 4, 10, 100, eval_id=eval_id)

                completed = subprocess.run(
                    [sys.executable, str(SCRIPT), str(root)],
                    capture_output=True, text=True, check=False,
                )
                self.assertEqual(completed.returncode, 0, completed.stderr)
                result = json.loads((root / "benchmark.json").read_text())
                self.assertEqual(len(result["runs"]), len(runs))
                self.assertIsNone(result["metadata"]["runs_per_configuration"])
                if label == "uneven":
                    self.assertIn("delta", result["run_summary"])
                    self.assertNotIn("delta_unavailable_reason", result["metadata"])
                self.assertIn("run counts vary by evaluation and configuration",
                              (root / "benchmark.md").read_text())

    def test_cli_combines_timing_sources_without_replacing_zero_values(self):
        cases = [
            ("split sources", {"total_duration_seconds": 12}, {
                "total_duration_seconds": 99, "total_tokens": 321,
            }, (12, 321)),
            ("inline tokens", {"total_tokens": 500}, {
                "total_duration_seconds": 9, "total_tokens": 321,
            }, (9, 500)),
            ("inline zeroes", {"total_duration_seconds": 0, "total_tokens": 0}, {
                "total_duration_seconds": 99, "total_tokens": 321,
            }, (0, 0)),
            ("sibling zero tokens", {"total_duration_seconds": 12}, {
                "total_tokens": 0,
            }, (12, 0)),
            ("legacy fallback", {"total_duration_seconds": 5}, None, (5, 800)),
        ]
        for label, inline, sibling, expected in cases:
            with self.subTest(case=label), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                self.write_run(root, "with_skill", 1, 4, 10, 100)
                run = root / "eval-2" / "with_skill" / "run-1"
                grading = run / "grading.json"
                data = json.loads(grading.read_text())
                data["timing"] = inline
                data["execution_metrics"] = {"output_chars": 800}
                grading.write_text(json.dumps(data))
                timing = run / "timing.json"
                if sibling is None:
                    timing.unlink()
                else:
                    timing.write_text(json.dumps(sibling))

                completed = subprocess.run(
                    [sys.executable, str(SCRIPT), str(root)],
                    capture_output=True, text=True, check=False,
                )
                self.assertEqual(completed.returncode, 0, completed.stderr)
                result = json.loads((root / "benchmark.json").read_text())
                recorded = result["runs"][0]["result"]
                self.assertEqual((recorded["time_seconds"], recorded["tokens"]), expected)
                summary = result["run_summary"]["with_skill"]
                self.assertEqual((summary["time_seconds"]["mean"], summary["tokens"]["mean"]),
                                 expected)

    def test_cli_preserves_graded_runs_when_optional_timing_is_not_an_object(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.write_run(root, "with_skill", 1, 4, 12, 321)
            self.write_run(root, "with_skill", 2, 3, 5, 800)
            self.write_run(root, "with_skill", 3, 2, 7, 0)
            runs = root / "eval-2" / "with_skill"

            no_sidecar = runs / "run-2"
            grading = no_sidecar / "grading.json"
            data = json.loads(grading.read_text())
            data["timing"] = {"total_duration_seconds": 0}
            data["execution_metrics"] = {"output_chars": 800}
            grading.write_text(json.dumps(data))
            (no_sidecar / "timing.json").write_text("null")

            bad_inline = runs / "run-3" / "grading.json"
            data = json.loads(bad_inline.read_text())
            data["timing"] = []
            data["execution_metrics"] = {"output_chars": 900}
            bad_inline.write_text(json.dumps(data))

            subprocess.run([sys.executable, str(SCRIPT), str(root)],
                           capture_output=True, text=True, check=True)
            result = json.loads((root / "benchmark.json").read_text())
            self.assertEqual(
                [(run["run_number"], run["result"]["pass_rate"], run["result"]["time_seconds"],
                  run["result"]["tokens"]) for run in result["runs"]],
                [(1, 1.0, 12, 321), (2, 0.75, 0, 800), (3, 0.5, 7, 0)],
            )

    def test_cli_reports_zero_when_no_runs_are_completed(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "eval-2" / "with_skill" / "run-1").mkdir(parents=True)

            completed = subprocess.run(
                [sys.executable, str(SCRIPT), str(root)],
                capture_output=True, text=True, check=False,
            )
            self.assertEqual(completed.returncode, 0, completed.stderr)
            result = json.loads((root / "benchmark.json").read_text())
            self.assertEqual(result["runs"], [])
            self.assertEqual(result["metadata"]["runs_per_configuration"], 0)
            self.assertIn("**Evals**: none (0 runs each per configuration)",
                          (root / "benchmark.md").read_text())

    def test_cli_does_not_compare_an_unfinished_configuration_to_measured_data(self):
        cases = [
            ("with_skill", "without_skill", "with_skill", False, 3),
            ("with_skill", "without_skill", "without_skill", True, 3),
            ("new_skill", "old_skill", "new_skill", True, 3),
            ("candidate", "control", "candidate", True, 3),
            ("candidate", "control", "control", True, 0),
        ]
        for primary, baseline, finished, discover_unfinished, passed in cases:
            with self.subTest(finished=finished, discovered=discover_unfinished), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                self.write_run(root, finished, 1, passed, passed * 4, passed * 100)
                unfinished = baseline if finished == primary else primary
                if discover_unfinished:
                    (root / "eval-2" / unfinished / "run-1").mkdir(parents=True)

                completed = subprocess.run(
                    [sys.executable, str(SCRIPT), str(root)],
                    capture_output=True, text=True, check=True,
                )
                result = json.loads((root / "benchmark.json").read_text())
                self.assertNotIn("delta_unavailable_reason", result["metadata"])
                summary = result["run_summary"]
                self.assertEqual(list(summary), [primary, baseline])
                self.assertEqual(summary[unfinished], {})
                self.assertEqual(summary[finished]["pass_rate"]["mean"], passed / 4)
                self.assertIn(f"{unfinished.replace('_', ' ').title()}: unavailable", completed.stdout)
                self.assertIn("Delta:         —", completed.stdout)
                cells = [f"{passed / 4:.0%} ± 0%" if name == finished else "—"
                         for name in (primary, baseline)]
                markdown = (root / "benchmark.md").read_text()
                self.assertIn(f"| Pass Rate | {cells[0]} | {cells[1]} | — |", markdown)
                if passed == 0:
                    self.assertIn("| Time | — | 0.0s ± 0.0s | — |", markdown)
                    self.assertIn("| Tokens | — | 0 ± 0 | — |", markdown)

    def test_cli_withholds_delta_for_completed_but_mismatched_evaluations(self):
        cases = [
            ("with_skill", "without_skill", [(2, 4)], [(5, 0)]),
            ("new_skill", "old_skill", [(2, 0), (5, 4)], [(2, 0)]),
            ("candidate", "control", [(2, 0)], [(2, 0), (5, 4)]),
        ]
        for primary, baseline, a, b in cases:
            with self.subTest(primary=primary), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                for config, runs in [(primary, a), (baseline, b)]:
                    for eval_id, passed in runs:
                        self.write_run(root, config, 1, passed, passed * 4, passed * 100, eval_id)

                completed = subprocess.run(
                    [sys.executable, str(SCRIPT), str(root)],
                    capture_output=True, text=True, check=True,
                )
                result = json.loads((root / "benchmark.json").read_text())
                self.assertEqual(len(result["runs"]), len(a) + len(b))
                self.assertEqual(result["metadata"]["delta_unavailable_reason"], "different_evaluation_ids")
                self.assertIsNone(result["metadata"]["runs_per_configuration"])
                summary = result["run_summary"]
                self.assertNotIn("delta", summary)
                self.assertEqual(summary[primary]["pass_rate"]["mean"], sum(passed for _, passed in a) / (4 * len(a)))
                self.assertEqual(summary[baseline]["pass_rate"]["mean"], sum(passed for _, passed in b) / (4 * len(b)))
                message = "Delta unavailable: the compared configurations ran different evaluations."
                self.assertIn(message, completed.stdout)
                self.assertIn(message, (root / "benchmark.md").read_text())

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
