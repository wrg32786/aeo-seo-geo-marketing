# Site audit: https://new.example/

5 page(s) audited from a local source. 17 distinct problem(s) found across 19 failed check(s).

## Fix this first

**JSON-LD URLs point at another host** (P0, Host consolidation, check `schema.url_host`)

2 url or @id value(s) are not on new.example. The markup tells parsers the entity lives somewhere else.

- rewrite url, @id, mainEntityOfPage and breadcrumb items to the canonical host

Affected: https://new.example/

## Action plan

Ordered by priority, then category weight, then pages affected.

| # | Priority | Area | Problem | Pages | Check |
|---|---|---|---|---|---|
| 1 | P0 | Host consolidation | JSON-LD URLs point at another host | 1 | `schema.url_host` |
| 2 | P0 | Host consolidation | Sitemap lists URLs on another host | 1 | `sitemap.cross_host` |
| 3 | P0 | Host consolidation | og:url points at another host | 1 | `social.og_url_host` |
| 4 | P1 | Crawl and index | Internal URL returns an error | 1 | `links.broken_internal` |
| 5 | P1 | Host consolidation | Call-to-action links leave the site | 1 | `links.cta_cross_host` |
| 6 | P1 | Host consolidation | Links point at an old host | 1 | `links.old_host` |
| 7 | P1 | Host consolidation | og:image is served from an old host | 1 | `social.og_image_host` |
| 8 | P1 | AI crawler access | PerplexityBot is blocked from / | 1 | `robots.ai_search.perplexitybot` |
| 9 | P2 | Crawl and index | Fetched page is absent from the sitemap | 1 | `sitemap.target_missing` |
| 10 | P2 | On-page | Pages share the same title | 2 | `metadata.title_duplicate` |
| 11 | P2 | Host consolidation | llms.txt links to an old host | 1 | `llms.old_host_links` |
| 12 | P2 | On-page | Meta description is missing | 1 | `metadata.description_missing` |
| 13 | P2 | Content and E-E-A-T | Commercial offer omits a material price or availability fact | 1 | `offer.material_fact_gap` |
| 14 | P2 | Structured data | JSON-LD dates are invalid | 1 | `schema.dates` |
| 15 | P2 | Images | Images are missing alternative text | 1 | `images.alt_missing` |
| 16 | P3 | Images | Images have no width and height | 2 | `images.dimensions` |
| 17 | P3 | Images | Alt text is a filename, a generic word or very long | 1 | `images.alt_quality` |

### 1. JSON-LD URLs point at another host

- Priority: P0
- Check: `schema.url_host` (Host consolidation)
- Why: 2 url or @id value(s) are not on new.example. The markup tells parsers the entity lives somewhere else.
- Fix:
  - rewrite url, @id, mainEntityOfPage and breadcrumb items to the canonical host
- Affected:
  - https://new.example/

### 2. Sitemap lists URLs on another host

- Priority: P0
- Check: `sitemap.cross_host` (Host consolidation)
- Why: 1 of 4 URLs are not on new.example. 1 of them on an old host. Search engines ignore sitemap entries for a host the sitemap does not belong to.
- Fix:
  - regenerate the sitemap with the canonical host in every &lt;loc>
- Affected:
  - https://new.example/sitemap.xml

### 3. og:url points at another host

- Priority: P0
- Check: `social.og_url_host` (Host consolidation)
- Why: og:url is https://old.example/ but the page is on new.example. Shares and previews credit the other host.
- Fix:
  - set og:url to this page's canonical URL
- Affected:
  - https://new.example/

### 4. Internal URL returns an error

- Priority: P1
- Check: `links.broken_internal` (Crawl and index)
- Why: https://new.example/join answered HTTP 404 (linked from https://new.example/pricing).
- Fix:
  - restore the page, redirect it, or remove the link and the sitemap entry
- Affected:
  - https://new.example/join

### 5. Call-to-action links leave the site

- Priority: P1
- Check: `links.cta_cross_host` (Host consolidation)
- Why: 1 of 1 call-to-action link(s) go to another host. Expected for a checkout or newsletter provider; a bug if it is your old domain.
- Fix:
  - point each call to action at the canonical host
- Affected:
  - https://new.example/

### 6. Links point at an old host

- Priority: P1
- Check: `links.old_host` (Host consolidation)
- Why: 1 link(s) on this page still go to a host you are moving away from.
- Fix:
  - rewrite the links to the canonical host
- Affected:
  - https://new.example/

### 7. og:image is served from an old host

- Priority: P1
- Check: `social.og_image_host` (Host consolidation)
- Why: og:image is https://old.example/img/card.png. The preview image breaks when the old host goes away.
- Fix:
  - host the image on the canonical host and update og:image
- Affected:
  - https://new.example/

### 8. PerplexityBot is blocked from /

- Priority: P1
- Check: `robots.ai_search.perplexitybot` (AI crawler access)
- Why: PerplexityBot is how Perplexity finds pages to cite in its search answers. This is separate from model training.
- Fix:
  - add a User-agent: PerplexityBot group with Allow: / if you want Perplexity search to cite the site
  - leave the training crawler rules as they are
- Affected:
  - https://new.example/robots.txt

### 9. Fetched page is absent from the sitemap

- Priority: P2
- Check: `sitemap.target_missing` (Crawl and index)
- Why: The final URL is not listed in the sampled sitemap.
- Fix:
  - add the intended canonical URL when sitemap inclusion is appropriate
- Affected:
  - https://new.example/pricing

### 10. Pages share the same title

- Priority: P2
- Check: `metadata.title_duplicate` (On-page)
- Why: This title is also used by 1 other page(s), so search results cannot tell them apart.
- Fix:
  - give each page its own title that says what that page answers
- Affected:
  - https://new.example/about
  - https://new.example/blog/first-post

### 11. llms.txt links to an old host

- Priority: P2
- Check: `llms.old_host_links` (Host consolidation)
- Why: 1 link(s) point at a host you are moving away from.
- Fix:
  - rewrite the links to the canonical host
- Affected:
  - https://new.example/llms.txt

### 12. Meta description is missing

- Priority: P2
- Check: `metadata.description_missing` (On-page)
- Why: No meta description was found.
- Fix:
  - add a truthful summary for search snippets
- Affected:
  - https://new.example/pricing

### 13. Commercial offer omits a material price or availability fact

- Priority: P2
- Check: `offer.material_fact_gap` (Content and E-E-A-T)
- Why: The page presents an offer but no visible price or explicit availability path was detected.
- Fix:
  - show current price/availability or clearly explain how to obtain it
- Affected:
  - https://new.example/

### 14. JSON-LD dates are invalid

- Priority: P2
- Check: `schema.dates` (Structured data)
- Why: dateModified 2026-02-01 is earlier than datePublished.
- Fix:
  - use real ISO 8601 dates that match the visible page
- Affected:
  - https://new.example/blog/first-post

### 15. Images are missing alternative text

- Priority: P2
- Check: `images.alt_missing` (Images)
- Why: Found 1 images without alt text.
- Fix:
  - add useful alt text or an explicit empty alt for decorative images
- Affected:
  - https://new.example/pricing

### 16. Images have no width and height

- Priority: P3
- Check: `images.dimensions` (Images)
- Why: 1 of 1 images reserve no space, so the page shifts as they load (CLS).
- Fix:
  - add width and height attributes that match the image's aspect ratio
- Affected:
  - https://new.example/
  - https://new.example/pricing

### 17. Alt text is a filename, a generic word or very long

- Priority: P3
- Check: `images.alt_quality` (Images)
- Why: 1 image(s) have alt text that does not describe the image.
- Fix:
  - describe what the image shows in a short phrase, or use alt="" for decoration
- Affected:
  - https://new.example/pricing

## Check pass rates

Share of named deterministic checks that passed. It is not a ranking, citation or traffic prediction. Method and weights: `references/scoring.md`.

| Area | Weight | Passed | Failed | Review | Not measured | Pass rate |
|---|---|---|---|---|---|---|
| Crawl and index | 25 | 56 | 2 | 0 | 0 | 97% (56/58) |
| Host consolidation | 15 | 18 | 7 | 0 | 24 | 72% (18/25) |
| On-page | 15 | 47 | 3 | 0 | 0 | 94% (47/50) |
| Structured data | 10 | 21 | 1 | 3 | 0 | 95% (21/22) |
| AI crawler access | 10 | 10 | 1 | 0 | 0 | 91% (10/11) |
| Content and E-E-A-T | 10 | 12 | 1 | 1 | 0 | 92% (12/13) |
| Images | 5 | 5 | 4 | 4 | 1 | 56% (5/9) |
| Transport and security headers | 5 | 4 | 0 | 0 | 6 | 100% (4/4) |
| Performance | 5 | 0 | 0 | 0 | 0 | not measured |

Weighted pass rate: **89%** over 95 of 100 weight points.
Left out because nothing was measured: Performance.
**3 P0 problem(s) are open, so this percentage is not a health signal.**

## Needs a human decision

| Check | What | Pages |
|---|---|---|
| `content.thin` | Page has little visible text: 25 visible words in the initial HTML. Fine for a contact page; thin for a page meant to answer a question. | 1 |
| `images.format` | Images are JPEG, PNG or GIF with no srcset: 1 image(s) could be offered as WebP or AVIF with a fallback. File weight was not measured. | 3 |
| `images.lazy_loading` | No image uses loading=lazy: 3 images after the first load eagerly. Lazy loading the ones below the fold saves bandwidth. | 1 |
| `schema.recommended_properties` | Some recommended properties are absent: Organization: logo, sameAs. Add them only where the page shows the fact. | 3 |

## Not measured

These stay unknown. They are not counted as passes or failures.

- `hosts.http_to_https`: The http address was not measured (4)
- `hosts.old_host`: The old host address was not measured (16)
- `hosts.www_apex`: The www or bare domain address was not measured (4)
- `images.alt_missing`: Images carry an alt attribute (1)
- `headers.csp`: Not measured for a local file (1)
- `headers.frame_protection`: Not measured for a local file (1)
- `headers.hsts`: Not measured for a local file (1)
- `headers.nosniff`: Not measured for a local file (1)
- `headers.referrer_policy`: Not measured for a local file (1)
- `transport.https`: Not measured for a local file (1)

## AI crawler policy

From https://new.example/robots.txt (HTTP 200).

| Crawler | Operator | Used for | Allowed |
|---|---|---|---|
| Googlebot | Google | classic search | yes |
| bingbot | Microsoft | classic search | yes |
| OAI-SearchBot | OpenAI | AI search and citation | yes |
| Claude-SearchBot | Anthropic | AI search and citation | yes |
| PerplexityBot | Perplexity | AI search and citation | no |
| ChatGPT-User | OpenAI | user-requested fetch | yes |
| Claude-User | Anthropic | user-requested fetch | yes |
| Perplexity-User | Perplexity | user-requested fetch | yes |
| GPTBot | OpenAI | model training | no |
| ClaudeBot | Anthropic | model training | yes |
| Google-Extended | Google | model training | yes |
| Applebot-Extended | Apple | model training | yes |
| CCBot | Common Crawl | model training | yes |
| meta-externalagent | Meta | model training | yes |
| Bytespider | ByteDance | model training | yes |
| Amazonbot | Amazon | model training | yes |

Blocking a training crawler is your choice and does not affect AI search citation.

llms.txt: present, 2 link(s), has problems.

## Pages audited

| URL | Status | Title | Findings |
|---|---|---|---|
| https://new.example/ | 200 | Field Notes: a weekly letter about small-team operations | 2 |
| https://new.example/about | 200 | About Field Notes and how to contact us | 1 |
| https://new.example/blog/first-post | 200 | About Field Notes and how to contact us | 1 |
| https://new.example/pricing | 200 | Field Notes membership pricing | 4 |
| https://new.example/join | 404 |  | 1 |

Most common page findings: `robots.ai_search_blocked` x4, `offer.material_fact_gap` x1, `images.alt_missing` x1, `metadata.description_missing` x1, `sitemap.target_missing` x1, `links.broken_internal` x1.

## Limitations

- Initial HTML only. No browser rendering, so content added by JavaScript is not seen.
- No index, ranking, citation or traffic observation. Those need Search Console and the citation log.
- Image file weight and Core Web Vitals are not measured unless the PageSpeed step is run.

## Deliberately not done

- No opaque readiness score. The pass rates above are counts of named checks.
- No claim that passing these checks leads to indexing, ranking, citation or traffic.
- No content was generated, changed or published.
- No failure for a missing `llms.txt`.
