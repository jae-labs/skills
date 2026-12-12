"""Exercise the metadata rules used by the Skill packager without a YAML dependency."""

from pathlib import Path
from runpy import run_path
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / "skills/skill-creator/scripts/quick_validate.py"
validate_frontmatter = run_path(str(SCRIPT))["_validate_frontmatter"]


class SkillMetadataTests(unittest.TestCase):
    def test_requires_nonblank_name_and_description(self):
        valid_metadata = {"name": "review-notes", "description": "Revisa anotações úteis."}
        for field in ("name", "description"):
            for blank in ("", " \t\n", "\u00a0"):
                with self.subTest(field=field, blank=blank):
                    self.assertEqual(
                        validate_frontmatter(valid_metadata | {field: blank}),
                        (False, f"{field.title()} must not be blank"),
                    )

        self.assertEqual(validate_frontmatter(valid_metadata), (True, "Skill is valid!"))
