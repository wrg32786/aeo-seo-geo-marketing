# Moving to a New Canonical Domain

Use this module when a brand switches its main domain (for example `old.example` to `new.example`) or when Search Console says the page you care about is an alternate of some other host. The short answer: fix the canonical tag first, then redirect the old host, then tell Google with the Change of Address tool. Doing those out of order leaves the new domain unindexed.

## 1. Know the symptom

In Search Console URL Inspection on the new domain, the page shows:

- Coverage: `Alternate page with proper canonical tag`
- User-declared canonical and Google-selected canonical both on the old host

That means Google crawled the new page, read its `rel=canonical`, and did what it was told: indexed the old host instead. A sitemap on the new domain does not override this. The sitemap report will show URLs submitted and 0 indexed for as long as the canonical points away.

`python scripts/od.py audit https://new.example/` reports this as `canonical.cross_host` (P0). For a local file, pass the live address: `python scripts/od.py audit public/index.html --url https://new.example/`.

## 2. Run order

1. **Canonical and social tags.** On every page that should rank on the new domain, set `rel=canonical`, `og:url`, `og:image` and `twitter:image` to the new host. Add a self-referencing canonical to pages that have none. Update JSON-LD `url` and `@id` values too.
2. **Internal links.** Change hard-coded links to the old host. A client-side script that rewrites links after load is a fallback for readers, not a signal crawlers rely on.
3. **Sitemap and robots.txt** on the new host, listing only new-host URLs that are indexable and self-canonical. Submit it in Search Console.
4. **Redirect the old host.** Serve a permanent redirect (301 or 308) from each old URL to its new equivalent, path for path, not everything to the homepage. Keep subdomains that still do a job (a newsletter platform, an API host) out of the redirect until they have a new-host home.
5. **Verify the old domain** in Search Console as a Domain property with the same Google account, then run the Change of Address tool from the old property. It only works after the homepage 301 is live, and it does not move subdomains, including `www`; run it for each variant you used.
6. **Update everything you control off-site**: GitHub About and homepage fields, social bios, profile READMEs, newsletter footers, directory listings. The entity record in `templates/entity-record.yaml` should already hold the new URL.
7. **Keep the redirects** for at least 180 days, longer while Google still sends traffic to the old URLs, and keep paying for the old domain for at least a year.

## 3. Checks

- URL Inspection on the new homepage shows Google-selected canonical on the new host. Request indexing after the canonical fix ships.
- The old homepage returns 301 or 308 to the new homepage, not 200.
- The Sitemaps report on the new property moves off 0 indexed.
- Performance data shifts from the old property to the new one over a few weeks. Expect some ranking movement while Google recrawls.

## 4. Sources

- [Google: Site moves with URL changes](https://developers.google.com/search/docs/crawling-indexing/site-move-with-url-changes) [O]
- [Search Console Help: Change of Address tool](https://support.google.com/webmasters/answer/9370220) [O]
