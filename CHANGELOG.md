# Changelog

All notable changes to Organic Discovery are documented here.

## Unreleased

Fixes from the review of 0.6.0:

- `od.py site` now tests up to three of the site's own paths, next to `/`, on the http, www and old-host addresses. Before, only `/` was tested, so an old host whose home page redirected passed while its inner pages still answered 200 or all forwarded to the new home page.
- `hosts` and `site` test each `--old-host` with and without `www`. The pass title names the path that was tested.
- A host name with an empty or over-long label, and an unparseable link in `llms.txt`, now give an input error or an unmeasured link. Before, they gave a traceback.
- When the start page does not answer 2xx, the site audit reports `http.error_status` and leaves the page's other checks and its security headers `unknown`. Before, it judged the body of the error page.
- A check with nothing to judge is `unknown`, not a pass: canonical checks with no canonical link, heading, link and image checks with none on the page, and JSON-LD checks with no JSON-LD. `claims.provenance_gap` and `offer.material_fact_gap` are reported when they fail and are no longer counted as passes.
- The multi-page example outputs were regenerated for these changes. The suite is now 137 tests. A non-numeric port in a sitemap or canonical URL no longer crashes the URL comparison.

## 0.6.0 (2026-12-15)

The site toolkit and plugin release. It follows a row-by-row comparison with claude-seo v3.0.0, recorded in `docs/GAP-LIST.md`.

Site audit:

- Added `od.py site` and `od.py page`. `site` reads robots.txt and the sitemap, crawls up to 200 pages one request at a time, obeys robots.txt, stays on the start host, and writes `site-audit.json`, `report.md` and a self-contained `report.html`. It also accepts a local build folder with `--base-url`.
- Added an action plan that groups failures by check and puts the single biggest fix first: priority, then area weight, then pages affected.
- Added check pass rates per area. Each rate is passed over passed plus failed, with numerator and denominator. `review` and `unknown` checks are counted and shown but never enter a rate, and a category with nothing measured is left out. The reports print "not a health signal" when a P0 is open. `opaque_score` stays `null`. The method and weights are in `references/scoring.md`.
- Added `od.py hosts`: the http form, the www or bare-domain form and any `--old-host` must reach the canonical URL through permanent redirects that keep the path. An old host that still answers 200 is P0.
- Added checks for `og:url`, `og:image`, call-to-action links, JSON-LD `url` and `@id`, sitemap entries and `llms.txt` links that point at another host.
- Added `od.py robots`: policy for 16 crawlers by role (search, AI search, user-triggered fetch, training) with RFC 9309 matching. A blocked AI search crawler fails. A blocked training crawler never does.
- Added `od.py sitemap`: reachability, well-formed XML, size limits, absolute locations, cross-host and http URLs, duplicates, lastmod format, and, in a crawl, listed URLs that redirect, error or are noindex.
- Added `od.py llms validate` and `od.py llms generate`. A missing `llms.txt` is never a failure. Generation uses each page's own title and description.
- Added `od.py schema validate` (context, required properties for 18 types, dates, leftover placeholders, FAQ questions visible, URLs on the wrong host) and `od.py schema generate`, which refuses to write a field you did not supply.
- Added 10 JSON-LD templates: Article, BlogPosting, BreadcrumbList, Person, Course, Product, a newsletter Organization, Event, LocalBusiness and VideoObject. There are now 14.
- Added `od.py headers` (HTTPS, HSTS, nosniff, frame protection, CSP, Referrer-Policy), a mixed-content check, image markup checks (dimensions, alt quality, lazy loading, formats), a snippet-control check, and duplicate title and description checks across pages.
- Added `od.py psi` and `site --psi`: Core Web Vitals field data from the free PageSpeed Insights API with an optional key. Missing field data stays `unknown` and lab numbers never become a check.
- Added `od.py doctor`.

Packaging:

- Added a Claude Code plugin manifest and marketplace file. `claude plugin validate .` passes.
- Added 13 sub-skills under `skills/` (`od` is the `/od` command hub) and 6 subagent definitions under `agents/`. The root `SKILL.md` routes to the sub-skills, so the one-line git clone install still works.
- Added `install.sh` and `install.ps1`. They clone or update one folder, run the doctor, install no packages and refuse to touch a folder that is not this skill.
- Added `docs/ARCHITECTURE.md`, `docs/COMMANDS.md`, `docs/INSTALLATION.md`, `docs/TROUBLESHOOTING.md`, `docs/GAP-LIST.md` and `CONTRIBUTORS.md`.

Security:

- Added `scripts/od_urlsafety.py`, adapted from claude-seo's `url_safety.py` (MIT). Every fetch now also refuses internal hostnames such as `localhost` and cloud metadata names, IPv4-mapped IPv6, NAT64, 6to4, Teredo and carrier-grade NAT addresses, obfuscated IPv4 forms such as `2130706433` and `0x7f.0.0.1`, and URLs with whitespace, a backslash or percent-encoding in the authority. The fetcher already connected to the address it had validated, which is what stops DNS rebinding; that is unchanged.
- The HTML report escapes every value that came from a fetched page and loads nothing external. Sitemap XML with a DOCTYPE or ENTITY declaration is refused. The local-folder source cannot read outside its root. The PageSpeed key is stripped from error messages.

Validation and CI:

- Added `scripts/validate_layout.py`, called by `validate_skill.py`. It checks the plugin manifests, sub-skill and subagent frontmatter, templates, the 400-line limit for new files, and that no script imports a module outside the standard library.
- Added `examples/sample-multipage/`, a five-page fixture of a half-finished domain move, compared byte for byte in CI.
- Added 105 tests in 14 new files. The suite is now 128 tests. None of them uses the network; one file runs the real fetcher against a server on 127.0.0.1.
- Prepared a Windows CI job, an installer step and the site example `cmp` as `docs/ci-workflow-additions.patch`. They are not in the workflow yet. The site example is still regenerated and compared in CI, because `validate_skill.py` does it.

Fixed after an independent review of this release, each with a regression test:

- The crawl no longer follows an internal link that redirects to another site, no longer audits a redirecting alias and its target as two pages, applies robots.txt rules to the query string, and compares sitemap URLs in normalized form.
- A sitemap or an `llms.txt` link that could not be fetched is `unknown`, not a failure. A gzip sitemap is `unknown` (it is not decompressed). A catch-all HTML page at `/llms.txt` during a crawl counts as no file.
- `schema generate` treats every template value as an example, including literals such as a price of 0 or `InStock`. A field is written only if you passed it with `--set`.
- `schema.url_host` checks breadcrumb items and top-level entities, and no longer flags an author or publisher whose own URL is elsewhere.
- Malformed URLs in a page, sitemap, redirect or `llms.txt` (for example `http://[oops`) no longer end the run with a traceback. This also fixes `od.py audit`.
- A robots.txt `Crawl-delay` line no longer splits a user-agent group. The sitemap DOCTYPE refusal scans the whole file. `report.md` neutralizes page text that would start a heading or a link.
- `od.py audit C:\path\page.html` works: a Windows drive letter is no longer read as a URL scheme. Console output is forced to UTF-8 so a redirected Windows pipe cannot crash on page text.
- `install.sh` no longer exits 1 after a successful install, resolves a relative `--dir`, and leaves a Codex link alone unless it points at this skill. `install.ps1` clones beside the target so the move never crosses drives.

Behavior changes to existing commands:

- Output files are now written with LF line endings on every platform, and paths recorded inside outputs use forward slashes. On Linux and macOS the bytes are unchanged and no committed expected file changed. On Windows this makes the committed fixtures match. `.gitattributes` keeps text files LF.
- The default User-Agent is now `OrganicDiscovery/0.6.0`.
- The roadmap phases after v0.5 moved up by one: the GitHub-backed operator is now v0.7.

Earlier in this cycle:

- Added `canonical.cross_host` (P0): the audit now says plainly when a page's canonical points at a different host, which is how a new domain ends up as "Alternate page with proper canonical tag" in Search Console. `www` and the bare domain count as the same host. Found by running the auditor on a real domain move.
- Added `od.py audit --url` so a local HTML file can be checked against the address it is deployed at.
- Fixed a false positive: `alt=""` on a decorative image is correct markup and is no longer reported as missing alt text. Only a missing attribute is. Evidence now shows `"alt": null` for a missing attribute.
- Added `references/domain-move.md` with the run order for switching a main domain, and `Organization` and `WebSite` JSON-LD templates for the homepage. Three new tests bring the suite to 23.
- Added the question-first playbook as reference modules routed from `SKILL.md`: `references/playbook.md` (end-to-end run order with dated evidence notes), `references/audit-checklist.md`, `references/question-mapping.md`, `references/page-templates.md`, `references/entity-consistency-kit.md`, `references/distribution-playbook.md` and `references/citation-checks.md`.
- Added fill-in templates in `templates/`: a README template, an HTML page template, `FAQPage` and `SoftwareApplication` JSON-LD, a canonical entity record, and CSV logs for question maps, citation checks and distribution.
- Added `scripts/check_front_page.py`, a standard-library check for a direct-answer opener, FAQ, evidence and limits, install, machine-changes and alternatives sections, em and en dashes, and superlatives. `validate_skill.py` runs it on the README, so CI enforces it. Five new tests bring the suite to 20.
- Rewrote the README front page: direct-answer opener, one-line install, playbook table, evidence and limits, what this changes on your machine, FAQ and neutral alternatives. The existing CLI documentation is kept under a CLI reference section.
- Removed em and en dashes from `SKILL.md` and the README; added playbook trigger evals.
- Recorded that Google stopped showing FAQ rich results on May 7, 2026 and that Google Search does not use `llms.txt`.

## 0.5.0 — 2026-08-24

- Added `od.py facts validate` with a canonical CSV contract, stable IDs, validation errors, publication gates, normalized output, existence and availability checks, source ownership, verification dates, evidence grades, owners, refresh triggers, limitations, markets, languages, prompt families, and expiry.
- Hard-blocked approved/public claims that lack provenance, refer to nonexistent or unavailable offers, omit maintenance ownership, are expired or prohibited, or make certification, safety, medical, or customer-result claims without independent evidence.
- Added `od.py shelf map` for exact-surface JSONL observations. Platform, surface, mode, model, market, language, device, account, session, prompt family, target entity, and branded state remain separate grouping dimensions.
- Added transparent shelf metrics for recommendation coverage, target participation, first-mentioned share, order, incumbent concentration, set agreement, volatility, source overlap, source ownership, retrieval, citation, fidelity, constraint satisfaction, and availability. Every rate includes its numerator and denominator.
- Added operational shelf states: `locked`, `contested`, `fragmented`, `open`, `unsafe`, and `unknown`, with machine-readable reasons and thresholds.
- Excluded branded validation runs from unbranded recommendation-share calculations.
- Added `od.py wedge plan` with hard gates for legitimate fit, publishable facts, offer existence and availability, observation sufficiency, unbranded exact-surface evidence, and safe/open shelf states.
- Unsafe, locked, unknown, unavailable, prohibited, and unsupported wedge candidates are rejected rather than merely receiving a lower score.
- Added versioned JSON Schemas for facts, observations, shelf maps, and wedge plans.
- Added the deterministic `examples/sample-shelf/` fixture with open, locked, fragmented, unsafe, branded, unavailable-offer, prohibited-claim, accepted, and rejected cases.
- Added eight v0.5-focused tests; the repository now runs fourteen regression tests plus byte-for-byte reproduction of both offline examples on Python 3.11 and 3.13.
- Updated the Agent Skill, README, output contracts, roadmap, release gates, metadata, CI, evals, and validator to the v0.5.0 capability boundary.
- Retained the no-opaque-score and no-fixed-time-to-shelf boundaries.

## 0.4.0 — 2026-08-24

- Added `scripts/od.py audit` for public HTTP(S) URLs and local HTML files.
- Added bounded standard-library remote fetching with public-IP validation, credential rejection, pinned connections, redirect revalidation, timeouts, response-size limits, and redirect limits.
- Added deterministic checks for HTTP behavior, crawler controls, index directives, canonicalization, initial HTML, JavaScript-only risk, metadata, headings, links, images, accessibility basics, sitemaps, JSON-LD, visible/schema agreement, entity and claim gaps, hidden content, and prompt-injection patterns.
- Added `audit.json`, `work-orders.json`, and `report.md` outputs with no opaque readiness score.
- Preserved unobservable activation, retrieval, context allocation, source selection, absorption, and behavior stages as `unknown`.
- Added exact work orders with owner, change, evidence, acceptance, delayed observation, and rollback.
- Added an intentionally broken offline sample site and committed expected artifacts.
- Added six focused regression tests and expanded CI to validate the package, tests, and fixture on Python 3.11 and 3.13.
- Updated README, Skill metadata, host metadata, output contracts, roadmap, definition of done, evals, contribution guidance, and citation metadata.

## 0.3.1 — 2026-08-24

- Reframed the North Star from a page auditor into an LLM-operated Organic Growth Operator.
- Added the complete closed loop: Business Truth, observation, demand and AI-shelf mapping, diagnosis, planning, owned-site execution, legitimate corroboration, validation, measurement, rollback, and learning.
- Added `docs/PRODUCT-VISION.md`, `docs/ROADMAP.md`, and `docs/DEFINITION-OF-DONE.md`.
- Added the `locked`, `contested`, `fragmented`, `open`, and `unsafe` AI-shelf model and a wedge-to-category expansion strategy.
- Added the Morrowen field observation as bounded evidence rather than a universal ranking tactic or timing promise.
- Added recommendation-integrity and authority-laundering checks.
- Added hard product/service existence, availability, evidence, and publication gates.
- Added operator modes from read-only audit through bounded continuous operation; supervised execution remains the default.
- Added explicit human approval for public third-party posting, identity-sensitive content, material claims, outreach, review requests, redirects, and other high-risk actions.
- Expanded output contracts for shelf maps, wedge records, publication gates, owned-asset briefs, source contributions, operator runs, and site-specific learning.
- Added an implementation roadmap beginning with a dependency-light deterministic auditor in v0.4, followed by truth/shelf mapping, GitHub execution, source earning, measurement adapters, CMS adapters, and bounded autonomy.
- Added validation rules that prevent planned commands and software from being presented as shipped capability.
- Updated README, Agent Skill metadata, host metadata, trigger evals, citation metadata, and agent instructions.

## 0.3.0 — 2026-08-22

- Added canonical fact registry and claim provenance gates.
- Added dependency-layer repair order: access → routing → understanding → citability.
- Added exact surface isolation across API, web, app, Search, assistant, country, locale, language, account, personalization, and branded/unbranded sampling.
- Added first-party versus synthetic reconciliation and narrative-drift tracking.
- Added deterministic crawler/WAF/rendering checks and prompt-injection diagnostics to the operating doctrine.
- Added market-specific source ecosystems and no-owned-site mode.
- Added work orders with risk, acceptance, observation windows, and rollback.
- Added traffic/conversion attribution as a measurable lower bound rather than visibility theater.
- Applied the Organic Discovery workflow to the repository’s own GitHub surface.
- Reworked the README around an answer-first SEO/AEO/GEO identity, installation, use cases, differentiation, outputs, and evidence.
- Added OpenAI host metadata, GitHub Actions validation, `AGENTS.md`, contribution guidance, security reporting, citation metadata, and a public self-audit.

## 0.2.0 — 2026-08-22

- Added prompt portfolio research, persona variants, multi-engine tracking, citation gaps, grounding-query capture, and recurring monitoring.
- Added source-earning workflow across editorial sources, communities, reviews, directories, GitHub, and other recurring citation ecosystems.
- Kept `llms.txt`, fixed GEO scores, and manufactured mentions explicitly non-mandatory.

## 0.1.0 — 2026-08-22

- Initial evidence-grounded SEO/AEO/GEO skill.
- Added eight-stage discovery model, platform adapters, vertical adapters, measurement protocol, source register, output contracts, validator, and trigger evaluations.
