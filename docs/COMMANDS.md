# Commands

Two ways to call the same things: slash commands inside Claude Code, and the CLI. The slash commands load a sub-skill, which runs the CLI and interprets the result.

In the examples, `od.py` means `python scripts/od.py` from a clone, or `python "<install folder>/scripts/od.py"` from anywhere. On Windows use `python`; on macOS and Linux `python3` also works.

## Slash commands

Available after either install. With the plugin they also appear as `/organic-discovery:od`.

| Command | What it does |
|---|---|
| `/od audit <url>` | Crawl the site, run every check, report the action plan |
| `/od page <url>` | Every check on one URL or local HTML file |
| `/od technical <url>` | Crawl, index, canonical, robots, redirects, headers |
| `/od schema <url>` | Validate JSON-LD, or generate it from a template |
| `/od sitemap <url>` | Validate a sitemap |
| `/od content <url>` | Content and E-E-A-T review |
| `/od images <url>` | Image markup checks |
| `/od geo <url>` | AI search readiness |
| `/od llms <url>` | Validate or generate llms.txt |
| `/od agentic <url>` | AI crawler policy in robots.txt |
| `/od performance <url>` | Core Web Vitals |
| `/od hosts <url> <old-host>` | Host consolidation after a domain move |
| `/od plan <site>` | A sequenced plan from findings and questions |
| `/od doctor` | Check the install |

## Exit codes

| Code | Meaning |
|---|---|
| 0 | The command ran. For `site` and `page` this is true even when checks failed, unless `--fail-on` is set |
| 1 | A single-purpose check command found a failed check, `facts validate` found an invalid registry, `schema generate` had unfilled fields, or `doctor` found a required problem |
| 2 | Bad input or a fetch error. The message is on stderr |

## Options shared by commands that fetch

`--timeout SECONDS` (default 10), `--max-bytes N` (default 2,000,000), `--max-redirects N` (default 5), `--user-agent TEXT`, `--delay SECONDS` between requests (default 0.5), `--json` for the full result on stdout.

## Site toolkit

### `od.py site <url | directory>`

Crawl and audit. Writes `site-audit.json`, `report.md` and `report.html`.

```bash
python scripts/od.py site https://example.com --old-host old-example.com --max-pages 50 --output output/site
python scripts/od.py site ./dist --base-url https://example.com/ --output output/site
```

| Option | Meaning |
|---|---|
| `--output DIR` | Output folder (default `output/site`) |
| `--max-pages N` | Page limit, 1 to 200 (default 25) |
| `--old-host HOST` | A host you moved away from. Repeatable |
| `--base-url URL` | Required for a local directory: the URL it is deployed at |
| `--query TEXT` | A question the start page should answer. Repeatable |
| `--psi`, `--psi-key`, `--strategy` | Also query PageSpeed Insights for the start page. Sends the URL to Google |
| `--no-hosts` | Skip the http, www and old-host redirect checks |
| `--fail-on P0\|P1\|P2\|P3` | Exit 1 if a failed check has this priority or higher. For CI |

A local directory cannot show redirects or response headers, so those checks are `unknown`.

### `od.py page <url | file>`

The same checks on one page. A local file needs `--url`.

```bash
python scripts/od.py page https://example.com/pricing --output output/page
python scripts/od.py page ./index.html --url https://example.com/ --output output/page
```

### `od.py robots <url | file>`

Crawler policy for 16 crawlers, grouped as search, AI search, user-triggered fetch and training. `--path /some/page` tests a path other than `/`. A blocked training crawler is reported and never fails.

### `od.py sitemap <url | file>`

Protocol checks for a sitemap and one level of index children. A local file needs `--site URL`. `--old-host` raises the priority of URLs on a host you left.

### `od.py hosts <canonical-url>`

Fetches the http form, the www or bare-domain form and each `--old-host` with and without www, on `/` and each `--path`, and checks that every one reaches the canonical URL through permanent redirects.

```bash
python scripts/od.py hosts https://example.com/ --old-host old-example.com --path /about
```

### `od.py headers <url>`

HTTPS, HSTS, `X-Content-Type-Options`, frame protection, CSP, `Referrer-Policy`.

### `od.py schema list | validate | generate`

```bash
python scripts/od.py schema list
python scripts/od.py schema validate https://example.com/ --home
python scripts/od.py schema validate ./page.html --url https://example.com/page
python scripts/od.py schema generate product --site https://example.com \
  --set name="Widget" --set offers.price=49 --set offers.priceCurrency=USD --drop-unfilled --html
```

Every template value is an example. A field is written only when you pass it with `--set`; `--site` supplies the root URL and the root `@id`. `generate` exits 1 and lists the fields you have not supplied unless you pass `--drop-unfilled` (leave them out) or `--allow-placeholders` (write a draft). `--output FILE` writes to a file.

### `od.py llms validate | generate`

```bash
python scripts/od.py llms validate https://example.com --check-links
python scripts/od.py llms generate https://example.com --max-pages 50 --output llms.txt
```

`validate` exits 0 with a note when there is no file. llms.txt is optional. `generate` uses each page's own title and meta description and invents nothing.

### `od.py psi <url>`

Core Web Vitals field data from the PageSpeed Insights API. `--strategy mobile|desktop`, `--key KEY` or the `PAGESPEED_API_KEY` environment variable. Sends the URL to Google.

### `od.py doctor`

Checks Python, module imports, file layout, templates, version agreement and write access. `--network` adds one outbound fetch. `--json` for machine output.

## Core commands

### `od.py audit <url | file>`

One page. Writes `audit.json`, `work-orders.json` and `report.md` with the eight-stage diagnosis. `--url` gives a local file its deployed address. `--query` is repeatable.

### `od.py facts validate <registry.csv>`

Validates a fact registry and applies publication gates. `--output FILE`, `--as-of YYYY-MM-DD`.

### `od.py shelf map <observations.jsonl>`

Normalizes exact-surface AI observations and classifies each shelf. `--facts FILE`, `--output DIR`, `--as-of`.

### `od.py wedge plan <shelf-map.json>`

Applies hard gates to candidate wedges. `--facts FILE` (required), `--candidates FILE`, `--output FILE`.

## Repository checks

| Command | Checks |
|---|---|
| `python scripts/validate_skill.py` | The whole package: files, versions, links, fixtures, smoke runs, layout |
| `python scripts/validate_layout.py` | Plugin manifests, sub-skills, subagents, templates, stdlib-only imports, site example |
| `python scripts/check_front_page.py README.md` | A Markdown front page against the playbook |
| `python -m unittest discover -s tests -v` | The test suite |

## Output files

| File | Written by | Contract |
|---|---|---|
| `site-audit.json`, `report.md`, `report.html` | `site`, `page` | `schema_version: organic-discovery/site-audit/1.0`. Keys: `target`, `crawl`, `pages`, `robots`, `sitemap`, `llms`, `performance`, `scorecard`, `action_plan`, `checks`, `limitations`, `opaque_score` (always `null`) |
| `audit.json`, `work-orders.json`, `report.md` | `audit` | `references/output-contracts.md` |
| `facts.json` | `facts validate` | `schemas/fact-record.schema.json` |
| `normalized-observations.jsonl`, `shelf-map.json`, `shelf-report.md` | `shelf map` | `schemas/observation.schema.json`, `schemas/shelf-map.schema.json` |
| `wedge-plan.json` | `wedge plan` | `schemas/wedge-plan.schema.json` |
