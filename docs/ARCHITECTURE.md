# Architecture

Organic Discovery is three layers in one repository: instructions for an agent, a deterministic Python CLI, and fixtures that prove the CLI's output.

## Layout

```text
SKILL.md                    root Agent Skill: doctrine, router, capability boundary
skills/                     13 sub-skills, one folder each (od is the /od command hub)
agents/                     6 Claude Code subagent definitions, plus openai.yaml for Codex
.claude-plugin/             plugin.json and marketplace.json for the plugin install
references/                 playbook, evidence, platform and measurement modules, scoring
templates/                  README and page templates, CSV logs, 14 JSON-LD templates
scripts/                    the CLI (od.py) and its modules, validators
schemas/                    JSON Schemas for facts, observations, shelf maps, wedge plans
examples/                   three offline fixtures with committed expected output
tests/                      unittest suite, no network
docs/                       this folder
install.sh, install.ps1     installers that clone and run the doctor
```

One repository serves both install paths. As a git clone into a skills folder, the agent loads the root `SKILL.md`, which routes to `skills/*/SKILL.md` and `references/` by path. As a Claude Code plugin, the loader reads `skills/` and `agents/` directly and the root `SKILL.md` is reference material.

## The CLI

`scripts/od.py` is the only entry point. It owns four commands (`audit`, `facts`, `shelf`, `wedge`) and hands the rest to `od_site_cli.py`.

```text
od.py
├── audit            od_audit.py        one page, stage diagnosis, work orders
├── facts validate   od_truth.py        fact registry and publication gates
├── shelf map        od_shelf.py        exact-surface AI observations
├── wedge plan       od_shelf.py        hard-gated opportunity selection
└── od_site_cli.py
    ├── site, page   od_crawl.py        crawl, run every check, write reports
    ├── robots       od_robots.py       crawler policy by role
    ├── llms         od_llms.py         validate or generate llms.txt
    ├── sitemap      od_sitemap.py      protocol checks
    ├── hosts        od_hosts.py        redirects between hosts
    ├── headers      od_headers.py      HTTPS and security headers
    ├── schema       od_schema.py       JSON-LD validate and generate
    ├── psi          od_psi.py          PageSpeed Insights field data
    └── doctor       od_doctor.py       install check
```

Shared modules:

| Module | Job |
|---|---|
| `od_fetch.py` | The only code that opens a socket. Bounded reads, redirect limit, public addresses only |
| `od_urlsafety.py` | URL shape and address policy used by `od_fetch.py` |
| `od_source.py` | `RemoteSource` (live web) and `LocalSource` (a folder served as if deployed). Both return the same `Fetched` record |
| `od_checks.py` | The check record, the scorecard arithmetic and the action plan order |
| `od_page_checks.py` | Per-page checks the single-page auditor does not make |
| `od_report.py`, `od_report_html.py` | Markdown and HTML rendering of a site audit |

## Data flow of a site audit

```text
start URL or folder
  → fetch home page                      (a failure here is an error, not a finding)
  → robots.txt → policy table + checks
  → sitemaps (one index level) → checks + URL list
  → llms.txt, if present → checks
  → host variants (http, www, old hosts) → checks
  → home response headers → checks
  → page queue: start, sitemap URLs, then internal links, up to --max-pages
       each page → od_audit (findings) → named checks
                 → od_page_checks, od_schema → named checks
  → duplicate titles and descriptions across pages
  → optional PageSpeed step
  → scorecard + action plan
  → site-audit.json, report.md, report.html
```

Every check module returns the same record shape, so the scorecard and the reports do not know which module produced a row.

## Design rules

1. **Standard library only.** `validate_layout.py` parses every script and fails if an import is not stdlib or a sibling module.
2. **One fetch path.** No module other than `od_fetch.py` opens a connection, so the URL policy cannot be bypassed by a new check.
3. **Sources are injectable.** Checks take a source object. Tests pass a fake, the offline example passes a folder, production passes the network.
4. **Unknown is a status.** A check that could not run returns `unknown`. It never becomes a pass, a failure or a zero.
5. **Findings before numbers.** Reports lead with the action plan. Pass rates come after it and say what they are.
6. **Deterministic output.** The same input gives the same bytes. Three examples are regenerated and compared in CI.
7. **Fetched content is data.** Nothing read from a page changes what the tool does next, and the HTML report escapes every fetched value.
8. **New files stay under 400 lines.** Enforced by `validate_layout.py`.

## Security model

- Remote targets must be `http` or `https`, with no credentials, no whitespace, backslash or percent-encoding in the authority, and no internal hostname.
- A hostname is resolved once. Every returned address must be public, and the connection is made to that address, so a second DNS answer cannot redirect it (DNS rebinding).
- Each redirect hop is validated the same way before it is followed.
- Responses are capped by `--max-bytes`, redirects by `--max-redirects`, time by `--timeout`.
- `LocalSource` resolves every path and refuses anything outside its root folder.
- Sitemap XML with a DOCTYPE or ENTITY declaration is refused before parsing.
- The PageSpeed API key is read from an argument or the environment and is stripped from error messages. It is never written to an output file.

Report a problem through the process in `SECURITY.md`.

## Adding a check

1. Put it in the module that owns the area, or a new `od_*.py` module under 400 lines.
2. Return records built with `od_checks.check(...)`: a stable `id`, one of the nine categories, a status, a priority when it fails, evidence, and a fix.
3. Decide what `unknown` means for it and return that when the input is missing.
4. Add a test with an offline fixture.
5. If it runs in the crawl, regenerate `examples/sample-multipage/expected/` and read the diff before committing it.
6. Document it in the matching sub-skill and in `docs/COMMANDS.md`.
