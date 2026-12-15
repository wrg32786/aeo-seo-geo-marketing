# Troubleshooting

Start with the doctor. It names most problems.

```bash
python scripts/od.py doctor
```

## Install and startup

**`python3` is not recognized (Windows).** Use `python`. If that opens the Microsoft Store, install Python 3.11 or newer from python.org and tick "Add python.exe to PATH", or use the launcher: `py -3 scripts\od.py doctor`.

**`SyntaxError` or `TypeError` on import.** The Python is older than 3.11. `python --version` shows which one runs. The doctor's first line shows the interpreter path.

**PowerShell says running scripts is disabled.** Run the installer for this session only: `powershell -ExecutionPolicy Bypass -File .\install.ps1`.

**The installer refuses to overwrite a folder.** Something else is at `~/.claude/skills/organic-discovery`, or it is a copy without `.git`. Move it away or pass `--dir` (`-Dir`) with another path.

**`/od` is not found in Claude Code.** For a plugin install, run `/plugin` and confirm `organic-discovery` is enabled, then restart Claude Code. For a clone install there is no `/od` command; ask in words ("use Organic Discovery to audit ...") and the root skill routes the request.

**Garbled characters in the Windows terminal.** Reports are UTF-8. Run `chcp 65001` first, or open `report.html` in a browser.

**`validate_skill.py` reports differences in expected files on Windows.** The committed outputs use LF line endings. A clone made before `.gitattributes` was added may have CRLF copies. Clone again.

## Fetching

**`refusing non-public DNS result` or `refusing internal hostname`.** The target resolves to a private, loopback or link-local address. This is on purpose. To audit a site that is not public yet, build it to a folder and run `od.py site ./dist --base-url https://your-domain/`.

**`DNS resolution failed`.** The host does not exist from this machine. For `od.py hosts`, an `unknown` row on the www form usually means there is no www record, which is fine if nothing links to it.

**`response exceeds --max-bytes`.** Raise it: `--max-bytes 8000000`.

**HTTP 403 or 429, or a challenge page.** A firewall is refusing the request. The tool does not disguise itself. Allow the user agent `OrganicDiscovery/0.6.0` at the firewall, lower the rate with `--delay 2`, or audit a local build. A page that returns a challenge will show `rendering.javascript_only_risk` and thin content: check `pages[].status` and the title in `site-audit.json` before believing those findings.

**The crawl stops at 25 pages.** That is the default. Pass `--max-pages 200`. The report says when it stopped early and that site-wide counts are lower bounds.

**Pages are missing from the crawl.** The crawler reads the sitemap, then follows links in the initial HTML. Links added by JavaScript are not seen. URLs disallowed for `*` in robots.txt are skipped and listed under `crawl.skipped_by_robots`.

## Results that look wrong

**Almost every page has `rendering.javascript_only_risk`.** The site renders in the browser. The finding is correct for crawlers that do not run JavaScript. Googlebot does render, so treat this as a risk for AI crawlers and a prompt to consider server rendering, not as proof Google cannot see the page.

**`links.cta_cross_host` flags my checkout or newsletter provider.** That is a `review` row, not a failure, unless the link goes to a host you passed as `--old-host`. Review rows do not affect any pass rate.

**`social.og_image_host` flags my CDN.** Same: `review` unless it is an old host.

**`schema.url_host` fails but I did move domains.** That is the finding. The markup still names the old host. Update `url` and `@id`.

**`hosts.*` and `headers.*` are all `unknown`.** You audited a local folder or file. Redirects and headers exist only on a deployed site. Run `od.py hosts` and `od.py headers` against the live URL.

**`cwv.*` are `unknown`.** Chrome has too few real visits to report field data for the page or the origin. The lab numbers are printed for reference and are not a substitute.

**The pass rate is high but the site is broken.** Read the action plan. The rate counts checks; one P0 can outweigh all of it, and the report says so when a P0 is open. See `references/scoring.md`.

**llms.txt is missing and nothing failed.** Correct. It is optional.

**A sitemap over 2 MB shows as `unknown` and its URLs are not crawled.** The default `--max-bytes` is 2,000,000, so a larger sitemap is not read and the 50 MB limit check cannot run on it. Raise the limit, for example `--max-bytes 60000000`.

**A `.xml.gz` sitemap shows as `unknown`.** Compressed sitemaps are valid but are not decompressed here. Point the command at an uncompressed copy to check it.

**`--base-url must be the site root`.** A local folder is served as the root of the host. For a site that lives under a path, point the command at the folder that maps to the host root.

## PageSpeed

**HTTP 429 from PageSpeed Insights.** The keyless quota is used up. Set `PAGESPEED_API_KEY` (see `docs/INSTALLATION.md`).

**HTTP 400, "API key not valid".** The key is wrong or the PageSpeed Insights API is not enabled in that Google Cloud project.

**It times out.** A PageSpeed run can take over a minute on a slow page. Try again, or try `--strategy desktop`.

## Development

**A test fails after changing a check.** If the change is intended, regenerate the example and read the diff before committing it:

```bash
python scripts/od.py site examples/sample-multipage/site --base-url https://new.example/ --old-host old.example --output examples/sample-multipage/expected
git diff examples/sample-multipage/expected
```

**`validate_layout.py` says a script imports a third-party module.** The toolkit is standard library only. Find another way or leave the feature out.

**`validate_layout.py` says a file is too long.** New files stay under 400 lines. Split the module.

## Still stuck

Open an issue with the command, the doctor output and the last 20 lines of the error. Do not paste API keys, private URLs or customer data. Security problems go through `SECURITY.md`.
