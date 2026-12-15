# Scoring: check pass rates, not a score

Read this before quoting any percentage from a site audit or changing `scripts/od_checks.py`.

## The decision

Organic Discovery does not calculate an "SEO score" or a "GEO score". A single number invites the wrong question (how do I raise it) and hides the right one (what is broken). `audit.json` still carries `opaque_score: null` and `site-audit.json` carries the same field for the same reason.

Version 0.6 adds one thing that is easy to mistake for a score, so here is exactly what it is: a **check pass rate**. It counts how many named, deterministic checks passed. Nothing else goes into it.

## What is counted

Every check is a record with an `id`, a `category`, a `status` and its `evidence`. Status is one of:

| Status | Meaning | In the pass rate? |
|---|---|---|
| `pass` | The check ran and found nothing wrong | numerator and denominator |
| `fail` | The check ran and found a problem. It carries a priority, P0 to P3 | denominator only |
| `review` | The check ran and a person has to decide | no |
| `unknown` | The check could not be measured | no |

For each category:

```text
pass rate = passed / (passed + failed)
```

Each rate is written with its numerator and denominator, like every rate in this repo. When the denominator is zero the rate is `null`, never 0 and never 100.

On a multi-page crawl a check is counted once per page it ran on. A missing meta description on 1 page of 30 is 29 passes and 1 failure, not one failure for the whole site.

## The weights

The weighted pass rate is the weighted mean of the category rates, over the categories that were measured.

| Category | Weight | Why this weight |
|---|---|---|
| Crawl and index | 25 | A page that cannot be fetched, is blocked or is noindex cannot rank or be cited. Everything else depends on it. |
| Host consolidation | 15 | A split or half-moved host sends ranking signals to the wrong address. It is common after a domain move and invisible from inside one page. |
| On-page | 15 | Titles, descriptions, headings and language are how a result is understood and shown. |
| Structured data | 10 | Helps systems understand a page when it matches visible content. Google says no special schema is required for AI features. |
| AI crawler access | 10 | Decides whether AI search crawlers may fetch the site at all. A narrow set of checks, so a modest weight. |
| Content and E-E-A-T | 10 | Only the parts a script can see: hidden text, unsourced claims, authorship, trust links. Content quality itself is judged by a person. |
| Images | 5 | Accessibility and layout stability. Rarely the reason a page is not found. |
| Transport and security headers | 5 | A trust and safety matter. Not a confirmed ranking or citation signal. |
| Performance | 5 | Core Web Vitals field data. A page experience signal that Google says does not outrank relevance. Measured only when the PageSpeed step runs. |

The weights are a judgement about what blocks discovery first. They are not derived from a ranking study, and no study supports a precise figure. They sum to 100. A category with nothing measured is left out and the result says how many weight points were measured (`weight_measured`), so missing data cannot raise or lower the number.

## How to read it

- Read the action plan first. It is ordered by priority, then category weight, then pages affected. Its first row is the thing to fix.
- A high pass rate with an open P0 is a broken site. The reports say "not a health signal" when any P0 is open. The fixture in `examples/sample-multipage/` shows this on purpose: 90% with three P0 problems.
- Compare a site with itself over time, with the same page limit. Do not compare two sites.
- Quote a rate with its counts: "On-page 94% (47 of 50)".

## What it is not

- Not a prediction of ranking, citation, recommendation, traffic or revenue.
- Not a measure of content quality, brand strength, backlinks or anything off the site.
- Not comparable with the health scores other tools print. Those use different checks and weights.

## Tracing a number

Every point is traceable. In `site-audit.json`:

```text
scorecard.categories[i].passed  == count of checks where category == id and status == "pass"
scorecard.categories[i].failed  == count of checks where category == id and status == "fail"
```

`tests/test_crawl.py` asserts this for the fixture and `scripts/validate_layout.py` asserts it for the committed example on every CI run.

## Changing it

Changing a weight, adding a category or moving a check between categories changes every committed expected output. Follow the fixture discipline in `AGENTS.md`, state the reason in the changelog, and update the table above in the same commit.
