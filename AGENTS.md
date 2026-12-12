# AGENTS.md

## Overview

- Curated Agent Skills catalog for the AIgile SDLC (`skills/<skill-name>/SKILL.md`), indexed in `skills.sh.json`.

## Commands

- `python3 -m json.tool skills.sh.json > /dev/null` — validate catalog JSON
- `npx --yes --package markdownlint-cli2@0.18.1 -- markdownlint-cli2 "**/*.md"` — lint Markdown against `.markdownlint-cli2.yaml`
- `actionlint` — lint `.github/workflows/*.yml`

## Constraints

- Every skill listed under `groupings[].skills` in `skills.sh.json` must have a matching
  `skills/<name>/SKILL.md` file (enforced in `.github/workflows/ci.yml`).
- Keep `SKILL.md` files concise, self-contained, and compliant with `.markdownlint-cli2.yaml`.
- Verify links when editing docs or skill references (`.github/workflows/link-checks.yml`).
- All code changes must go through a pull request with passing CI checks; merge only after CI passes.
- Every time code changes, scan and update affected docs, tests, and CI workflows in the same change.

## Testing

Follow the [JAE Labs testing guidelines](https://github.com/jae-labs/.github/blob/main/AGENTS.md#testing).

## Engineering Principles & Org Standards

Follow the shared JAE Labs [engineering principles](https://github.com/jae-labs/.github/blob/main/AGENTS.md#engineering-principles), [CI and security](https://github.com/jae-labs/.github/blob/main/AGENTS.md#ci-and-security), [dependencies and releases](https://github.com/jae-labs/.github/blob/main/AGENTS.md#dependencies-and-releases), and [pull request rules](https://github.com/jae-labs/.github/blob/main/AGENTS.md#pull-requests).
