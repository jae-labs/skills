"""Offline regression tests for the standalone skill review viewer."""

import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SKILL_CREATOR = Path(__file__).resolve().parents[1] / "skills/skill-creator"
SCRIPT = SKILL_CREATOR / "eval-viewer/generate_review.py"
BENCHMARK_SCRIPT = SKILL_CREATOR / "scripts/aggregate_benchmark.py"


class ReviewViewerTests(unittest.TestCase):
    def render_data(self, workspace, *args):
        output = workspace / "review.html"
        completed = subprocess.run(
            [sys.executable, str(SCRIPT), str(workspace), "--static", str(output), *args],
            capture_output=True, text=True, check=False,
        )
        self.assertEqual(completed.returncode, 0, completed.stderr)
        embedded = re.search(r"const EMBEDDED_DATA = (.+);", output.read_text())
        self.assertIsNotNone(embedded)
        return json.loads(embedded[1])

    def test_static_review_embeds_explicit_eval_metadata_and_top_level_outputs(self):
        with tempfile.TemporaryDirectory() as tmp:
            workspace = Path(tmp)
            for run_name, eval_id, prompt in [
                ("a-eval-twenty", 20, "Twentieth prompt"),
                ("b-eval-two", 2, "Second prompt"),
            ]:
                run = workspace / run_name
                (run / "outputs").mkdir(parents=True)
                (run / "outputs" / "answer.txt").write_text(run_name)
                (run / "eval_metadata.json").write_text(json.dumps({
                    "eval_id": eval_id,
                    "prompt": prompt,
                }))

            runs = self.render_data(workspace)["runs"]
            self.assertEqual([run["eval_id"] for run in runs], [2, 20])
            self.assertEqual([run["prompt"] for run in runs], ["Second prompt", "Twentieth prompt"])
            self.assertEqual(runs[0]["outputs"], [{
                "name": "answer.txt",
                "type": "text",
                "content": "b-eval-two",
            }])

    def test_static_review_embeds_the_generated_benchmark_without_losing_results(self):
        with tempfile.TemporaryDirectory() as tmp:
            workspace = Path(tmp)
            for configuration, passed in (("with_skill", 2), ("without_skill", 1)):
                run = workspace / "eval-2" / configuration / "run-1"
                (run / "outputs").mkdir(parents=True)
                (run / "outputs" / "answer.txt").write_text(f"Answer from {configuration}")
                (run / "eval_metadata.json").write_text(json.dumps({
                    "eval_id": 2, "prompt": "Summarize meeting notes",
                }))
                (run / "grading.json").write_text(json.dumps({
                    "summary": {
                        "pass_rate": passed / 2, "passed": passed,
                        "failed": 2 - passed, "total": 2,
                    },
                    "expectations": [{
                        "text": "Includes next actions", "passed": True, "evidence": "Fixture action",
                    }],
                }))

            output = workspace / "comparison.json"
            aggregate = subprocess.run(
                [sys.executable, str(BENCHMARK_SCRIPT), str(workspace),
                 "--skill-name", "meeting-notes", "--output", str(output)],
                capture_output=True, text=True, check=False,
            )
            self.assertEqual(aggregate.returncode, 0, aggregate.stderr)
            benchmark = json.loads(output.read_text())
            self.assertEqual(benchmark["run_summary"]["delta"]["pass_rate"], "+0.50")
            self.assertEqual(len(benchmark["runs"]), 2)

            view = self.render_data(workspace, "--benchmark", str(output))
            self.assertEqual(view["benchmark"], benchmark)
            self.assertEqual(
                {run["outputs"][0]["content"] for run in view["runs"]},
                {"Answer from with_skill", "Answer from without_skill"},
            )
