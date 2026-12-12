.PHONY: ci

ci:
	python3 -m json.tool skills.sh.json > /dev/null
	python3 -c 'import json; from pathlib import Path; c = json.loads(Path("skills.sh.json").read_text()); m = sorted({n for g in c["groupings"] for n in g["skills"] if not (Path("skills") / n / "SKILL.md").is_file()}); assert not m, "Missing: " + ", ".join(m)'
	python3 -m unittest discover -s tests -v
