# AGENTS.md

## Overview

- Curated Agent Skills catalog for the AIgile SDLC (`skills/<skill-name>/SKILL.md`), indexed in `skills.sh.json`.

## Commands

- `make ci` — validate catalog JSON, verify grouped skill paths, and run regression tests
- `npx --yes --package markdownlint-cli2@0.18.1 -- markdownlint-cli2 "**/*.md"` — lint Markdown against `.markdownlint-cli2.yaml`
- `actionlint` — lint `.github/workflows/*.yml`

## Constraints

- Every skill listed under `groupings[].skills` in `skills.sh.json` must have a matching
  `skills/<name>/SKILL.md` file (enforced by `make ci` via the shared Python workflow).
- Keep `SKILL.md` files concise, self-contained, and compliant with `.markdownlint-cli2.yaml`.
- Verify links when editing docs or skill references (`.github/workflows/link-checks.yml`).
- Every time code changes, scan and update affected docs and CI workflows in the same change.

## Testing

Skill Markdown is a product artifact, not just documentation: run `make ci` for changes to `SKILL.md` as well as code and catalog changes.

Follow the [JAE Labs testing guidelines](https://github.com/jae-labs/.github/blob/main/AGENTS.md#testing).

## Engineering Principles & Org Standards

Follow the shared JAE Labs [engineering principles](https://github.com/jae-labs/.github/blob/main/AGENTS.md#engineering-principles), [CI and security](https://github.com/jae-labs/.github/blob/main/AGENTS.md#ci-and-security), [dependencies and releases](https://github.com/jae-labs/.github/blob/main/AGENTS.md#dependencies-and-releases), and [pull request rules](https://github.com/jae-labs/.github/blob/main/AGENTS.md#pull-requests).
