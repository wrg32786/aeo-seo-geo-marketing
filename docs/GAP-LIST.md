# Gap list: Organic Discovery against claude-seo v3.0.0

This compares this repository at v0.5.0 with [AgriciDaniel/claude-seo](https://github.com/AgriciDaniel/claude-seo) v3.0.0 (commit `e878b34`, MIT License), and records what the v0.6.0 release did about each gap.

The two projects have different centers. claude-seo is a wide SEO toolkit with paid-data extensions and a browser. Organic Discovery is an evidence-first operator with fact governance and a standard-library CLI. The aim of v0.6.0 was parity on the things a site owner needs from a site audit, not a copy of the whole surface.

Status words: **closed** (we now do this), **partly** (we do the core of it, the rest is listed), **not doing** (a deliberate choice, with the reason).

## Structure and packaging

| Gap | claude-seo v3.0.0 | We had (v0.5.0) | v0.6.0 | Status |
|---|---|---|---|---|
| Sub-skills | 30 skill folders (23 core, 1 orchestrator, 1 framework, 5 extension mirrors) | 1 root `SKILL.md` with 19 reference files | 13 sub-skills under `skills/`, routed from the root `SKILL.md` and from a hub skill `od` | partly. No sub-skills for backlinks, local, maps, e-commerce, hreflang, programmatic, competitor pages, content briefs, clustering, SXO, drift or publishing |
| Slash commands | `/seo <command>` through a user-invocable hub skill | none | `/od <command>` through the `od` hub skill: audit, page, technical, schema, sitemap, content, images, geo, llms, agentic, performance, hosts, plan, doctor | closed for the commands we ship |
| Subagents | 20 definitions in `agents/` | `agents/openai.yaml` only | 6 definitions: technical, content, schema, geo, sitemap, performance. `openai.yaml` kept | partly. 6 of 20, matching the areas we have checks for |
| Plugin marketplace | `.claude-plugin/plugin.json` and `marketplace.json` | none | both added; `claude plugin validate .` passes | closed |
| Codex manifest | `.codex-plugin/` (described as limited and untested) | Codex install by clone or `$skill-installer` | unchanged | not doing. The existing clone install already works for Codex |
| Extensions | 8 (DataForSEO, Firecrawl, Bing Webmaster, Matomo, PostHog, Shopify, Unlighthouse, image generation) | none | none | not doing. Each needs an account, a key or a paid plan. See "Deliberately not done" |
| Hooks | PreToolUse guards for spend, credentials and read-only analytics | none | none | not doing. There is no paid API or credential store here to guard |

## Checks and scripts

| Gap | claude-seo v3.0.0 | We had | v0.6.0 | Status |
|---|---|---|---|---|
| Multi-page crawl | `crawl_site.py`, bounded BFS, default 100 pages, ceiling 500 | one page per run | `od.py site`: sitemap first, then internal links, default 25 pages, ceiling 200, sequential, obeys robots.txt, stays on the host. Also crawls a local build folder | closed |
| robots.txt and AI crawlers | `agentic_check.py`: per-agent policy, Content-Signal, live user-agent probes | 8 crawlers through `urllib.robotparser` inside the page audit | `od.py robots`: 16 crawlers by role (search, AI search, user fetch, training), RFC 9309 matching, training blocks never fail | partly. No Content-Signal parsing and no live probes with spoofed user agents (we do not spoof) |
| llms.txt | validate and generate in the agentic tools | mentioned as optional in doctrine | `od.py llms validate` and `llms generate`. A missing file never fails | closed |
| Sitemap validation | `sitemap_discovery.py`: limits, index, lastmod, cross-host, duplicates, redaction | "parses or not" inside the page audit | `od.py sitemap`: 9 file checks plus 3 crawl checks | partly. No gzip sitemaps, no news or image sitemap rules, no generator |
| Host consolidation | `transport_check.py` follows http to https and www redirects | cross-host canonical on one page (P0) | `od.py hosts`: http, www against apex, and any old host, per path, with 200, 302, chain and wrong-target cases. og:url, og:image, CTA links, JSON-LD, sitemap and llms.txt on an old host are all checked | closed, and wider than claude-seo for the old-host case |
| Security headers | HSTS (with preload gaps), CSP, nosniff, frame, referrer, permissions, TLS details | none | `od.py headers`: HTTPS, HSTS, nosniff, frame protection, CSP, Referrer-Policy, plus mixed content | partly. No TLS certificate or protocol inspection, no HSTS preload analysis |
| Image checks | alt, size, formats, responsive, lazy, duplicates, IPTC, conversion | missing alt attribute | alt present and descriptive, width and height, lazy loading, legacy formats, og:image host | partly. Markup only. No file weights, no conversion, no metadata |
| JSON-LD validation | `validate-schema.py` hook, e-commerce validator, deprecated type list | parses, and 5 values match visible text | `od.py schema validate`: context, required and recommended properties for 18 types, dates, placeholders, URL host, FAQ visibility, no-rich-result notes | partly. Not a full Google rich-result eligibility test |
| Schema generation | `schema_generate.py` and `schema/templates.json` | 4 templates | 14 templates in `templates/jsonld/` and `od.py schema generate` with a refuse-unfilled gate | closed |
| Performance | PageSpeed Insights, CrUX history, LCP subparts, Lighthouse runs | none | `od.py psi`: PSI v5 field data for LCP, INP, CLS, lab reported separately, optional key | partly. No CrUX history, no LCP subparts, no local Lighthouse |
| Content quality | `content_quality.py`, readability, humanize, NLP | claim provenance, hidden text, author and date on articles | adds trust-page links, thin-page review, snippet controls; the sub-skill carries the human review steps | partly. No readability metrics. Deliberate: see below |
| Browser rendering, screenshots, visual | Playwright scripts with an egress guard | none | none | not doing. Needs Chromium and Playwright |
| Backlinks, keywords, SERP, local, maps, e-commerce data | scripts plus paid and free providers | none | none | not doing |
| Google APIs (GSC, GA4, Indexing, CrUX) | OAuth scripts | none | PSI only (keyless) | not doing for now. On the roadmap as measurement adapters |
| Drift baselines | baseline, compare, history | none | none | not doing in this release. `site-audit.json` is stable enough to diff by hand |

## Scoring and reporting

| Gap | claude-seo v3.0.0 | We had | v0.6.0 | Status |
|---|---|---|---|---|
| Score | SEO Health Score 0 to 100 from seven weighted categories, assembled by the model and checked by a validator | no score, on principle | check pass rates per category with numerator and denominator, documented weights, review and unknown excluded, "not a health signal" when a P0 is open. `opaque_score` stays `null` | closed in our own way. See `references/scoring.md` |
| Prioritized plan | `ACTION-PLAN.md` written by the model | work orders per finding | deterministic action plan: biggest fix first, grouped by check, with affected pages | closed |
| Markdown report | yes | yes, one page | site-level `report.md` | closed |
| HTML report | interactive workbench | none | self-contained `report.html`, no scripts, no external requests, dark mode | closed |
| PDF and XLSX reports | WeasyPrint and openpyxl | none | none | not doing. Both need third-party packages. Print the HTML to PDF |

## Install experience

| Gap | claude-seo v3.0.0 | We had | v0.6.0 | Status |
|---|---|---|---|---|
| Plugin install | `/plugin marketplace add` and `/plugin install` | none | same two commands | closed |
| Shell installer | `install.sh` with manifest, backup and pinned tag | one-line `git clone` | `install.sh`: clone or update, refuses to touch a folder that is not ours, `--uninstall`, `--codex` | closed. Simpler: no manifest, because we install one folder |
| Windows installer | `install.ps1`, `uninstall.ps1` | none | `install.ps1` with `-Uninstall` | closed, with a caveat: written and reviewed on Linux, not yet run on Windows |
| Doctor | `/seo doctor` | `validate_skill.py` (a repo validator, not an install check) | `od.py doctor` and `/od doctor` | closed |
| Setup step | `/seo setup` builds a Python environment and installs Chromium | nothing to set up | nothing to set up | our advantage. No packages, no browser |
| Python dependencies | about 20 packages including Playwright, lxml, WeasyPrint, Google clients | none | none. `validate_layout.py` now fails CI if any script imports a non-stdlib module | kept |

## Docs, tests, CI, security

| Gap | claude-seo v3.0.0 | We had | v0.6.0 | Status |
|---|---|---|---|---|
| Docs | ARCHITECTURE, COMMANDS, INSTALLATION, TROUBLESHOOTING, MCP, migration | ROADMAP, DEFINITION-OF-DONE, PRODUCT-VISION, SELF-AUDIT | adds ARCHITECTURE, COMMANDS, INSTALLATION, TROUBLESHOOTING, this file | closed |
| Tests | 229 test files | 23 tests in 3 files | 137 tests in 17 files, none using the network | partly. Far fewer, for a far smaller surface |
| CI | 3 workflows including a Windows smoke job | 1 workflow, Linux, Python 3.11 and 3.13 | same workflow; the validator it runs now also regenerates the site example. A Windows job, installer run and explicit site `cmp` are prepared in `docs/ci-workflow-additions.patch` | partly. The patch is not applied |
| SSRF and DNS rebinding | `url_safety.py`: strict resolve, DNS pinning, blocked metadata hosts, IPv6 transition ranges, CGNAT, obfuscated IPv4, authority confusion, proxy and browser guards | resolve once and connect to the checked address (already pinned), public-IP check, credential rejection, redirect revalidation | `od_urlsafety.py` adds blocked internal hostnames, IPv4-mapped IPv6 unwrapping, NAT64, 6to4, Teredo and CGNAT ranges, obfuscated IPv4 forms, and whitespace, backslash and percent-encoded authority rejection | closed for our fetch path. Proxy and browser guards do not apply: we use neither |
| Untrusted content rules in prompts | every agent | root skill | every sub-skill and agent, enforced by `validate_layout.py` | closed |
| Report output safety | escaping in generated HTML | Markdown only | HTML report escapes every fetched value; a test injects a script tag through a page title | closed |

## Deliberately not done

- **A single health score.** We ship counts of named checks and say what they are not. The repo's position on opaque scores is unchanged.
- **Paid data providers, backlink indexes, keyword volumes, rank tracking.** They need accounts and money, and their numbers are estimates that are easy to present as facts. The roadmap has measurement adapters for first-party data (Search Console) before any third-party provider.
- **A headless browser.** It would break the no-install promise and it is the largest part of claude-seo's security surface. The cost is real: we cannot see JavaScript-rendered content and we say so in every report.
- **Readability scores, AI-phrasing detectors and fixed "citable passage" lengths.** The evidence that any of them changes ranking or citation is weak, and `AGENTS.md` rules out fixed chunk sizes. The content sub-skill asks for a human read with quotes as evidence.
- **Spoofed crawler probes.** claude-seo can fetch a page with an AI crawler's user-agent string to see what a WAF does. We do not send another operator's user agent.
- **Content generation, publishing, image generation.** Out of scope for an audit toolkit, and public posting stays human-approved.
- **Local SEO, maps, e-commerce, hreflang and programmatic SEO sub-skills.** Each deserves real checks behind it. Adding a skill file with no deterministic check would be breadth for show.

## What we have that claude-seo does not

Kept, not added in this release: the fact registry with publication gates, exact-surface AI shelf mapping, hard-gated wedge planning, the eight-stage diagnosis that keeps unobservable stages `unknown`, work orders with acceptance tests and rollback, evidence labels on every recommendation, the front-page checker, and a CLI with no dependencies.
