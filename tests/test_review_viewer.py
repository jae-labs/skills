"""Offline regression tests for the standalone skill review viewer."""

import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "skills/skill-creator/eval-viewer/generate_review.py"


class ReviewViewerTests(unittest.TestCase):
    def render_runs(self, workspace):
        output = workspace / "review.html"
        completed = subprocess.run(
            [sys.executable, str(SCRIPT), str(workspace), "--static", str(output)],
            capture_output=True, text=True, check=False,
        )
        self.assertEqual(completed.returncode, 0, completed.stderr)
        embedded = re.search(r"const EMBEDDED_DATA = (.+);", output.read_text())
        self.assertIsNotNone(embedded)
        return json.loads(embedded[1])["runs"]

    def test_static_review_includes_runs_with_and_without_eval_metadata(self):
        with tempfile.TemporaryDirectory() as tmp:
            workspace = Path(tmp)
            for run_name, eval_id, prompt in [
                ("a-transcript", None, "Prompt from transcript"),
                ("b-eval-twenty", 20, "Twentieth prompt"),
                ("c-eval-two", 2, "Second prompt"),
            ]:
                run = workspace / run_name
                (run / "outputs").mkdir(parents=True)
                (run / "outputs" / "answer.txt").write_text(run_name)
                if eval_id is None:
                    (run / "transcript.md").write_text(f"## Eval Prompt\n\n{prompt}\n")
                else:
                    (run / "eval_metadata.json").write_text(json.dumps({
                        "eval_id": eval_id,
                        "prompt": prompt,
                    }))

            runs = self.render_runs(workspace)
            self.assertEqual([run["eval_id"] for run in runs], [2, 20, None])
            fallback = runs[-1]
            self.assertEqual(fallback["prompt"], "Prompt from transcript")
            self.assertEqual(fallback["outputs"], [{
                "name": "answer.txt",
                "type": "text",
                "content": "a-transcript",
            }])

    def test_static_review_includes_nested_outputs_with_distinct_relative_labels(self):
        with tempfile.TemporaryDirectory() as tmp:
            workspace = Path(tmp)
            outputs = workspace / "example" / "outputs"
            for directory in ("slides", "appendix"):
                (outputs / directory).mkdir(parents=True)
                (outputs / directory / "summary.md").write_text(f"{directory} summary")
            (outputs / "overview.txt").write_text("Top-level output")
            (outputs / "metrics.json").write_text("{}")
            (outputs / "slides" / "metrics.json").write_text("{}")
            scratch = workspace / "other"
            scratch.mkdir()
            (scratch / "draft.txt").write_text("Not a review output")
            (outputs / "linked-draft.txt").symlink_to(scratch / "draft.txt")
            (outputs / "slides" / "linked-dir").symlink_to(scratch, target_is_directory=True)

            [run] = self.render_runs(workspace)
            self.assertEqual(run["outputs"], [
                {
                    "name": "summary.md",
                    "relative_path": "appendix/summary.md",
                    "type": "text",
                    "content": "appendix summary",
                },
                {
                    "name": "overview.txt",
                    "type": "text",
                    "content": "Top-level output",
                },
                {
                    "name": "summary.md",
                    "relative_path": "slides/summary.md",
                    "type": "text",
                    "content": "slides summary",
                },
            ])

    def test_static_review_inherits_metadata_for_repeated_runs(self):
        with tempfile.TemporaryDirectory() as tmp:
            workspace = Path(tmp)
            evaluation = workspace / "summarize-report"
            baseline = evaluation / "without_skill" / "run-1"
            candidate = evaluation / "with_skill" / "run-1"
            for run in (baseline, candidate):
                (run / "outputs").mkdir(parents=True)
                (run / "outputs" / "answer.txt").write_text("Synthetic review output")
            (evaluation / "eval_metadata.json").write_text(json.dumps({
                "eval_id": 12,
                "prompt": "Shared summarization prompt",
            }))
            (candidate / "eval_metadata.json").write_text(json.dumps({
                "prompt": "Candidate-specific prompt",
            }))

            runs = {run["id"]: run for run in self.render_runs(workspace)}
            self.assertEqual(set(runs), {"summarize-report-with_skill-run-1",
                                         "summarize-report-without_skill-run-1"})
            self.assertEqual(runs["summarize-report-without_skill-run-1"]["prompt"],
                             "Shared summarization prompt")
            self.assertEqual(runs["summarize-report-with_skill-run-1"]["prompt"],
                             "Candidate-specific prompt")
            self.assertEqual([run["eval_id"] for run in runs.values()], [12, 12])

    def test_static_review_does_not_inherit_metadata_outside_workspace(self):
        with tempfile.TemporaryDirectory() as tmp:
            workspace = Path(tmp) / "iteration"
            (workspace / "outputs").mkdir(parents=True)
            (workspace / "outputs" / "answer.txt").write_text("Synthetic review output")
            (workspace.parent / "eval_metadata.json").write_text(json.dumps({
                "eval_id": 99,
                "prompt": "Prompt from a different workspace",
            }))

            [run] = self.render_runs(workspace)
            self.assertEqual(run["prompt"], "(No prompt found)")
            self.assertIsNone(run["eval_id"])
