"""Shared utilities for skill-creator scripts."""

from pathlib import Path



def parse_skill_md(skill_path: Path) -> tuple[str, str, str]:
    """Parse a SKILL.md file, returning (name, description, full_content)."""
    content = (skill_path / "SKILL.md").read_text()
    lines = content.split("\n")

    if lines[0].strip() != "---":
        raise ValueError("SKILL.md missing frontmatter (no opening ---)")

    end_idx = None
    for i, line in enumerate(lines[1:], start=1):
        if line.strip() == "---":
            end_idx = i
            break

    if end_idx is None:
        raise ValueError("SKILL.md missing frontmatter (no closing ---)")

    name = ""
    description = ""
    frontmatter_lines = lines[1:end_idx]
    i = 0
    while i < len(frontmatter_lines):
        line = frontmatter_lines[i]
        if line.startswith("name:"):
            name = line[len("name:"):].strip().strip('"').strip("'")
        elif line.startswith("description:"):
            value = line[len("description:"):].strip()
            # Handle YAML multiline indicators (>, |, >-, |-)
            if value in (">", "|", ">-", "|-"):
                continuation_lines: list[str] = []
                preserve_paragraphs = value == ">-"
                i += 1
                while i < len(frontmatter_lines):
                    continuation = frontmatter_lines[i]
                    if not (continuation.startswith(("  ", "\t")) or (
                        preserve_paragraphs and not continuation.strip()
                    )):
                        break
                    continuation_lines.append(continuation.strip())
                    i += 1
                if preserve_paragraphs:
                    description = _fold_paragraphs(continuation_lines)
                else:
                    description = " ".join(continuation_lines)
                continue
            else:
                description = value.strip('"').strip("'")
        i += 1

    return name, description, content


def _fold_paragraphs(lines: list[str]) -> str:
    """Fold ordinary text lines but preserve blank paragraph separators."""
    parts: list[str] = []
    blank_lines = 0
    for line in lines:
        if line:
            if parts:
                parts.append("\n" * blank_lines or " ")
            parts.append(line)
            blank_lines = 0
        elif parts:
            blank_lines += 1
    return "".join(parts)
