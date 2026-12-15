# AGENTS.md

## Purpose

This repository contains **Organic Discovery**, an evidence-grounded Agent Skill and deterministic Python toolchain for SEO, AEO, GEO, webpage auditing, Business Truth validation, exact-surface AI shelf mapping, truthful wedge planning, implementation, and measurement.

## Read order

1. Read `SKILL.md`.
2. Load only the references routed by the task.
3. Read `references/output-contracts.md` before changing machine-readable outputs.
4. Read `references/source-register.md` before changing platform doctrine or effectiveness claims.
5. Read `docs/ROADMAP.md` and `docs/DEFINITION-OF-DONE.md` before calling a planned capability shipped.
6. Read the relevant offline example before changing deterministic behavior.
7. Read `references/playbook.md` before changing the playbook modules or `templates/`.
8. Read `references/scoring.md` before changing `scripts/od_checks.py`, a check's category or a weight.
9. Read `docs/ARCHITECTURE.md` before adding a script, a check or a sub-skill.

## Current executable boundary

Version `0.6.0` ships:

- `python scripts/od.py audit`;
- `python scripts/od.py site`, `page`, `robots`, `sitemap`, `hosts`, `headers`, `schema`, `llms`, `psi` and `doctor`;
- `python scripts/od.py facts validate`;
- `python scripts/od.py shelf map`;
- `python scripts/od.py wedge plan`;
- `python scripts/check_front_page.py`;
- `python scripts/validate_layout.py`;
- 13 sub-skills in `skills/`, 6 subagent definitions in `agents/`, the plugin manifest in `.claude-plugin/`, `install.sh` and `install.ps1`;
- versioned schemas, three deterministic examples, and the playbook templates in `templates/`.

Browser rendering, backlink and keyword data, a live prompt scheduler, analytics connector, CMS publisher, dashboard, database, hosted service, and autonomous public posting remain planned capability.

## Change rules

- Fix the earliest shared dependency failure rather than patching every symptom.
- Prefer current official platform documentation over repositories, vendor studies, or community claims.
- Never convert a correlation, benchmark, or field report into a guaranteed ranking or citation claim.
- Keep platform, surface, mode, model, market, language, device, account, session, prompt family, target entity, and branded state separate unless the output explicitly preserves every component.
- Preserve unknown as unknown; do not convert missing data to `false` or zero.
- Branded validation must not inflate unbranded recommendation share.
- Seller-controlled evidence must not be relabeled as independent consensus.
- Unsafe, unavailable, prohibited, expired, unsupported, locked, or insufficient opportunities must fail their hard gate rather than disappear inside a weighted score.
- Do not require `llms.txt`, custom AI endpoints, fixed chunk sizes, fake freshness, or manufactured mentions.
- Any public numeric, comparative, or platform-behavior claim must include provenance and an evidence boundary.
- Keep `SKILL.md` below 500 lines; move depth into `references/`.
- Update the changelog and versioned artifacts together for material releases.
- Do not add a dependency for a check the Python standard library can perform correctly.
- Public third-party posting is human-approved by default.
- Write new documentation in a plain human voice with no em dashes, en dashes or superlatives. The README must pass `python scripts/check_front_page.py README.md`.
- Every remote fetch goes through `scripts/od_fetch.py`. Do not open a socket or call `urllib.request` anywhere else.
- A check returns `unknown` when it could not measure. It never returns a pass or a failure for missing data.
- Check pass rates count named checks. Do not add a field, a report line or a sub-skill sentence that presents one as an SEO or GEO score.
- A missing `llms.txt` and a blocked training crawler are never failures.
- New files stay under 400 lines. Keep the version in `skills/*/SKILL.md` and `.claude-plugin/plugin.json` equal to the project version.
- Code or wording adapted from another project carries a header naming the project and its license, and a row in `CONTRIBUTORS.md`.
- Files in `templates/` must stay valid (JSON parses; Markdown links point to anchors or full URLs, not repo-relative paths).

## Required checks

Run before every pull request:

```bash
python scripts/validate_skill.py
python -m unittest discover -s tests -v
python scripts/check_front_page.py README.md
```

The validator also regenerates the offline audit, site audit, Business Truth, shelf, and wedge outputs and compares them with committed expected artifacts. It runs `validate_layout.py`, which checks the plugin manifests, sub-skills, subagents, templates and the standard-library-only rule.

## Fixture discipline

When deterministic output changes intentionally:

1. explain the root-cause behavior change;
2. update the smallest relevant code path;
3. run the command against the fixture;
4. inspect the diff rather than copying blindly;
5. update the expected artifact;
6. keep one focused regression assertion;
7. confirm Python 3.11 and 3.13 CI.

## Pull-request summary

State:

- root cause;
- files changed;
- schema or contract changes;
- evidence class;
- deterministic validation performed;
- hard-gate behavior affected;
- any delayed outcome still awaiting observation;
- any tactic deliberately not applied;
- rollback path.
