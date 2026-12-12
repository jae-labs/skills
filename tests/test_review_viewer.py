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

            output = workspace / "review.html"
            completed = subprocess.run(
                [sys.executable, str(SCRIPT), str(workspace), "--static", str(output)],
                capture_output=True, text=True, check=False,
            )
            self.assertEqual(completed.returncode, 0, completed.stderr)
            embedded = re.search(r"const EMBEDDED_DATA = (.+);", output.read_text())
            self.assertIsNotNone(embedded)
            runs = json.loads(embedded[1])["runs"]
            self.assertEqual([run["eval_id"] for run in runs], [2, 20, None])
            fallback = runs[-1]
            self.assertEqual(fallback["prompt"], "Prompt from transcript")
            self.assertEqual(fallback["outputs"], [{
                "name": "answer.txt",
                "type": "text",
                "content": "a-transcript",
            }])
