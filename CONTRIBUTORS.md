# Contributors and credits

## Maintainer

- Will Gwyn ([wrg32786](https://github.com/wrg32786)), [The AIgent](https://theaigent.co)

## Credits

### claude-seo

Version 0.6.0 was built after a side-by-side comparison with [AgriciDaniel/claude-seo](https://github.com/AgriciDaniel/claude-seo) v3.0.0, which is MIT licensed, Copyright (c) 2026 agricidaniel. No file was copied whole. These parts adapt its ideas or data, and each adapted script says so in its header:

| File here | Adapted from claude-seo | What was taken |
|---|---|---|
| `scripts/od_urlsafety.py` | `scripts/url_safety.py` | The blocked metadata hostnames, the IPv6 transition and special-purpose ranges, the carrier-grade NAT range, obfuscated IPv4 handling and the authority-confusion rules. Rewritten for the standard library with no allowlists |
| `scripts/od_robots.py` | `scripts/agentic_check.py` | Reporting AI agents by role (search, user-triggered, training) |
| `scripts/od_sitemap.py` | `scripts/sitemap_discovery.py` | The list of protocol checks |
| `scripts/od_headers.py` | `scripts/transport_check.py` | The header list and the one-year HSTS threshold |
| `scripts/od_crawl.py` | `scripts/crawl_site.py` | The bounded sitemap-then-links crawl design |
| `scripts/od_schema.py` | `skills/seo-schema` | The verified-facts gate for generated markup |
| `install.sh`, `install.ps1` | `install.sh`, `install.ps1` | Wrapping the script in a function so a cut-off download runs nothing |
| `skills/`, `agents/`, `.claude-plugin/` | the same folders | The plugin layout and the hub-skill command pattern |

The comparison itself is in [docs/GAP-LIST.md](docs/GAP-LIST.md).

The MIT License requires that its notice travel with substantial portions of the software. The notice for the adapted portions:

```text
MIT License

Copyright (c) 2026 agricidaniel

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md).
