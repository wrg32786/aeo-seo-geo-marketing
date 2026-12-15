# Sample multi-page site

An offline fixture for `od.py site`. It is a small newsletter site that moved from `old.example` to `new.example` and left pieces behind. Nothing here is fetched from the network: the folder is served as if it were deployed at `https://new.example/`.

```bash
python scripts/od.py site examples/sample-multipage/site \
  --base-url https://new.example/ --old-host old.example --output output/site
```

The output must match `expected/` byte for byte. CI checks that on every push.

## What is planted in it

| Planted problem | Check that finds it | Priority |
|---|---|---|
| Home page `og:url` and Organization JSON-LD `url` still name the old host | `social.og_url_host`, `schema.url_host` | P0 |
| Sitemap lists one URL on the old host | `sitemap.cross_host` | P0 |
| Subscribe button links to the old host | `links.old_host`, `links.cta_cross_host` | P1 |
| `og:image` served from the old host | `social.og_image_host` | P1 |
| A link to `/join`, which does not exist | `links.broken_internal` | P1 |
| PerplexityBot disallowed in robots.txt | `robots.ai_search.perplexitybot` | P1 |
| GPTBot disallowed in robots.txt | none: a training block is the owner's choice | none |
| `llms.txt` links to the old host | `llms.old_host_links` | P2 |
| Two pages share a title | `metadata.title_duplicate` | P2 |
| Pricing page has no meta description and is not in the sitemap | `metadata.description_missing`, `sitemap.target_missing` | P2 |
| Blog post `dateModified` is before `datePublished` | `schema.dates` | P2 |
| Images with no alt, a generic alt, and no width or height | `images.alt_missing`, `images.alt_quality`, `images.dimensions` | P2, P3 |

## What it shows about the pass rate

The weighted check pass rate for this fixture is 90% while three P0 problems are open. That is the reason the report prints "not a health signal" next to the number and leads with the action plan. See `references/scoring.md`.

Redirect and header checks are `unknown` here because a local folder has neither. Run `od.py hosts` and `od.py headers` against a deployed site to measure them.
