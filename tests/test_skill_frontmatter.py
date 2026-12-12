"""Exercise optimizer frontmatter input without running an evaluation."""

from pathlib import Path
from runpy import run_path
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / "skills/skill-creator/scripts/utils.py"
parse_skill_md = run_path(str(SCRIPT))["parse_skill_md"]


class SkillFrontmatterTests(unittest.TestCase):
    def parse_frontmatter(self, description):
        content = f"---\nname: meeting-notes\n{description}\nlicense: MIT\n---\n\n# Notes\n"
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            (directory / "SKILL.md").write_text(content)
            name, actual, full_content = parse_skill_md(directory)
        self.assertEqual(name, "meeting-notes")
        self.assertEqual(full_content, content)
        return actual

    def test_folded_description_preserves_paragraphs_after_blank_lines(self):
        for separator, expected in (("\n\n", "\n"), ("\n\n\n", "\n\n"), ("\n  \n", "\n")):
            with self.subTest(separator=repr(separator)):
                result = self.parse_frontmatter(
                    f"description: >-\n  Summarize notes\n  from meetings.{separator}  Include next actions.\n"
                )
                self.assertEqual(result, f"Summarize notes from meetings.{expected}Include next actions.")

    def test_single_paragraph_folded_and_simple_quoted_descriptions(self):
        self.assertEqual(
            self.parse_frontmatter("description: >-\n  Summarize notes\n  from meetings."),
            "Summarize notes from meetings.",
        )
        self.assertEqual(
            self.parse_frontmatter('description: "Summarize notes from meetings."'),
            "Summarize notes from meetings.",
        )
