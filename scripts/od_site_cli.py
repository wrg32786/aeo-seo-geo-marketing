"""Argument parsing and handlers for the site toolkit commands of od.py.

od.py calls register() to add the subcommands and dispatch() to run one.
Commands that check one thing exit 1 when a check fails. `site` and `page`
exit 0 unless --fail-on names a priority, so a report run does not look like
a crash.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.parse
from pathlib import Path
from typing import Any

from od_checks import FAIL, P_ORDER
from od_fetch import DEFAULT_MAX_BYTES, DEFAULT_MAX_REDIRECTS, DEFAULT_TIMEOUT, DEFAULT_USER_AGENT, AuditError
from od_crawl import clean_url
from od_source import Fetched, LocalSource, RemoteSource, origin_of

SITE_COMMANDS = {"site", "page", "robots", "llms", "sitemap", "hosts", "headers", "schema", "psi", "doctor"}


class FileSource:
    """One local HTML file standing in for its deployed URL, with sibling robots, sitemap and llms files."""

    kind = "local"

    def __init__(self, path: Path, url: str) -> None:
        self.path, self.url, self.origin = path, urllib.parse.urldefrag(url)[0], origin_of(url)

    def fetch(self, url: str, *, max_redirects: int | None = None) -> Fetched:
        siblings = {self.origin + "/" + name: self.path.parent / name for name in ("robots.txt", "sitemap.xml", "llms.txt")}
        path = self.path if url.rstrip("/").lower() == self.url.rstrip("/").lower() else siblings.get(url)
        if path is None or not path.is_file():
            return Fetched(url, url, 404, {"content-type": "text/plain"}, "")
        kind = "text/html; charset=utf-8" if path.suffix in {".html", ".htm"} else "application/xml" if path.suffix == ".xml" else "text/plain; charset=utf-8"
        return Fetched(url, url, 200, {"content-type": kind}, path.read_text(encoding="utf-8", errors="replace"))


def _fetch_options(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--timeout", type=float, default=DEFAULT_TIMEOUT, help="per-request timeout in seconds")
    parser.add_argument("--max-bytes", type=int, default=DEFAULT_MAX_BYTES, help="maximum bytes per fetched resource")
    parser.add_argument("--max-redirects", type=int, default=DEFAULT_MAX_REDIRECTS, help="maximum redirects per resource")
    parser.add_argument("--user-agent", default=DEFAULT_USER_AGENT, help="HTTP User-Agent for remote fetches")
    parser.add_argument("--delay", type=float, default=0.5, help="seconds to wait between remote requests")
    parser.add_argument("--json", action="store_true", help="print the full JSON result instead of a summary")


def _site_options(parser: argparse.ArgumentParser, pages: bool) -> None:
    parser.add_argument("--output", default="output/site", help="directory for site-audit.json, report.md and report.html")
    parser.add_argument("--old-host", action="append", default=[], help="a host you moved away from; repeatable")
    parser.add_argument("--query", action="append", default=[], help="optional target query for the start page; repeatable")
    parser.add_argument("--psi", action="store_true", help="also query PageSpeed Insights for the start page (sends the URL to Google)")
    parser.add_argument("--psi-key", default=None, help="PageSpeed API key; defaults to the PAGESPEED_API_KEY environment variable")
    parser.add_argument("--strategy", default="mobile", choices=("mobile", "desktop"), help="PageSpeed strategy")
    parser.add_argument("--no-hosts", action="store_true", help="skip the http, www and old-host redirect checks")
    parser.add_argument("--fail-on", default=None, choices=("P0", "P1", "P2", "P3"), help="exit 1 if a failed check has this priority or higher")
    if pages:
        parser.add_argument("--base-url", default=None, help="for a local directory, the URL it is deployed at")
        parser.add_argument("--max-pages", type=int, default=25, help="page limit, 1 to 200")
    else:
        parser.add_argument("--url", default=None, help="for a local HTML file, the URL it is deployed at")
    _fetch_options(parser)


def register(commands: Any) -> None:
    site = commands.add_parser("site", help="crawl a site or a local build folder and run every check")
    site.add_argument("target", help="https URL, or a local directory with --base-url")
    _site_options(site, pages=True)
    page = commands.add_parser("page", help="run every check on one URL or local HTML file")
    page.add_argument("target", help="https URL, or a local HTML file with --url")
    _site_options(page, pages=False)

    robots = commands.add_parser("robots", help="report robots.txt policy for search, AI search and training crawlers")
    robots.add_argument("target", help="site URL, robots.txt URL, or a local robots.txt file")
    robots.add_argument("--path", default="/", help="URL path to test")
    _fetch_options(robots)

    llms = commands.add_parser("llms", help="validate or generate llms.txt (optional file)").add_subparsers(dest="llms_command", required=True)
    validate = llms.add_parser("validate", help="validate an llms.txt URL or file")
    validate.add_argument("target", help="site URL, llms.txt URL, or a local file")
    validate.add_argument("--old-host", action="append", default=[], help="a host you moved away from; repeatable")
    validate.add_argument("--check-links", action="store_true", help="fetch up to 50 linked URLs and report any that do not return 200")
    _fetch_options(validate)
    generate = llms.add_parser("generate", help="write llms.txt from the titles and descriptions of crawled pages")
    generate.add_argument("target", help="https URL, or a local directory with --base-url")
    generate.add_argument("--base-url", default=None, help="for a local directory, the URL it is deployed at")
    generate.add_argument("--name", default=None, help="site or project name for the H1; defaults to the home page title")
    generate.add_argument("--summary", default=None, help="one-paragraph summary; defaults to the home page meta description")
    generate.add_argument("--max-pages", type=int, default=50, help="page limit, 1 to 200")
    generate.add_argument("--output", default="llms.txt", help="file to write")
    _fetch_options(generate)

    sitemap = commands.add_parser("sitemap", help="validate an XML sitemap and its index children")
    sitemap.add_argument("target", help="sitemap URL or local sitemap file")
    sitemap.add_argument("--site", default=None, help="site URL the sitemap belongs to; needed for a local file")
    sitemap.add_argument("--old-host", action="append", default=[], help="a host you moved away from; repeatable")
    _fetch_options(sitemap)

    hosts = commands.add_parser("hosts", help="check that http, www and old hosts 301 to the canonical host")
    hosts.add_argument("canonical_url", help="the URL you want indexed, for example https://example.com/")
    hosts.add_argument("--old-host", action="append", default=[], help="a host you moved away from; repeatable")
    hosts.add_argument("--path", action="append", default=[], help="extra path to test on every host; repeatable")
    _fetch_options(hosts)

    headers = commands.add_parser("headers", help="check HTTPS and security headers on one URL")
    headers.add_argument("url")
    _fetch_options(headers)

    schema = commands.add_parser("schema", help="validate JSON-LD on a page or generate it from a template").add_subparsers(dest="schema_command", required=True)
    schema.add_parser("list", help="list the JSON-LD templates")
    check = schema.add_parser("validate", help="validate JSON-LD against the visible page")
    check.add_argument("target", help="https URL or local HTML file")
    check.add_argument("--url", default=None, help="for a local HTML file, the URL it is deployed at")
    check.add_argument("--old-host", action="append", default=[], help="a host you moved away from; repeatable")
    check.add_argument("--home", action="store_true", help="treat the page as the home page")
    _fetch_options(check)
    make = schema.add_parser("generate", help="fill a template with values you supply")
    make.add_argument("type", help="template name, see `schema list`")
    make.add_argument("--set", action="append", default=[], metavar="FIELD=VALUE", help="set a field by dotted path, for example offers.price=49; repeatable")
    make.add_argument("--site", default=None, help="site URL that replaces https://example.com in the template")
    make.add_argument("--drop-unfilled", action="store_true", help="remove every field you did not supply")
    make.add_argument("--allow-placeholders", action="store_true", help="write the draft even if placeholders remain")
    make.add_argument("--html", action="store_true", help="wrap the output in a script element")
    make.add_argument("--output", default=None, help="file to write; default is stdout")

    psi = commands.add_parser("psi", help="Core Web Vitals from the PageSpeed Insights API (sends the URL to Google)")
    psi.add_argument("url")
    psi.add_argument("--strategy", default="mobile", choices=("mobile", "desktop"))
    psi.add_argument("--key", default=None, help="API key; defaults to the PAGESPEED_API_KEY environment variable")
    psi.add_argument("--json", action="store_true", help="print the full JSON result instead of a summary")

    doctor = commands.add_parser("doctor", help="check that this install can run every command")
    doctor.add_argument("--network", action="store_true", help="also test one outbound fetch")
    doctor.add_argument("--json", action="store_true", help="print JSON")


def _remote(args: argparse.Namespace) -> RemoteSource:
    if args.timeout <= 0:
        raise AuditError("--timeout must be greater than zero")
    if not 0 <= args.max_redirects <= 20:
        raise AuditError("--max-redirects must be between 0 and 20")
    return RemoteSource(timeout=args.timeout, max_bytes=max(1024, args.max_bytes), max_redirects=args.max_redirects, user_agent=args.user_agent, delay=max(0.0, args.delay))


def _is_url(value: str) -> bool:
    try:
        return urllib.parse.urlsplit(value).scheme in {"http", "https"}
    except ValueError:  # for example an unclosed IPv6 bracket
        return False


def _read(target: str, args: argparse.Namespace, default_name: str | None = None) -> Fetched:
    """Fetch a URL, or read a local file as a 200 response. default_name turns a site URL into /robots.txt and the like."""
    if _is_url(target):
        if default_name and not urllib.parse.urlsplit(target).path.endswith(default_name):
            target = origin_of(target) + "/" + default_name
        return _remote(args).fetch(target)
    path = Path(target).expanduser()
    if not path.is_file():
        raise AuditError(f"not a URL or a readable file: {target}")
    return Fetched(path.as_posix(), path.as_posix(), 200, {}, path.read_text(encoding="utf-8", errors="replace"))


def _emit(args: argparse.Namespace, checks: list[dict[str, Any]], extra: dict[str, Any] | None = None) -> int:
    failed = [row for row in checks if row["status"] == FAIL]
    if getattr(args, "json", False):
        print(json.dumps({"checks": checks, **(extra or {})}, indent=2, ensure_ascii=False))
    else:
        for row in checks:
            where = f" [{row['url']}]" if row["url"] else ""
            print(f"{row['status'].upper():7} {row['priority'] or '  '} {row['id']}: {row['title']}{where}")
            if row["status"] != "pass" and row["detail"]:
                print(f"           {row['detail']}")
        print(f"{len(checks)} check(s), {len(failed)} failed.")
    return 1 if failed else 0


def _run_site(args: argparse.Namespace, single: bool) -> int:
    from od_crawl import add_performance, run_site_audit
    from od_report import render_markdown
    from od_report_html import render_html

    if _is_url(args.target):
        source: Any = _remote(args)
        start = args.target
    elif single:
        if not args.url or not _is_url(args.url):
            raise AuditError("a local HTML file needs --url with the http(s) address it is deployed at")
        path = Path(args.target).expanduser()
        if not path.is_file():
            raise AuditError(f"local target is not a file: {args.target}")
        start = clean_url(args.url)
        source = FileSource(path, start)
    else:
        if not args.base_url:
            raise AuditError("a local directory needs --base-url with the http(s) address it is deployed at")
        source, start = LocalSource(Path(args.target).expanduser(), args.base_url, max_bytes=args.max_bytes), args.base_url
    result = run_site_audit(source, start, max_pages=1 if single else args.max_pages, old_hosts=args.old_host, queries=args.query, check_hosts=not args.no_hosts)
    if args.psi:
        from od_psi import fetch_psi, psi_checks

        try:
            payload = fetch_psi(result["target"]["start_url"], strategy=args.strategy, key=args.psi_key or os.environ.get("PAGESPEED_API_KEY"))
            add_performance(result, *psi_checks(payload, result["target"]["start_url"], args.strategy))
        except AuditError as exc:
            result["limitations"].append(f"PageSpeed Insights step failed: {exc}")
    output = Path(args.output).expanduser()
    output.mkdir(parents=True, exist_ok=True)
    for name, text in (("site-audit.json", json.dumps(result, indent=2, ensure_ascii=False) + "\n"), ("report.md", render_markdown(result)), ("report.html", render_html(result))):
        (output / name).write_text(text, encoding="utf-8", newline="\n")
    plan = result["action_plan"]
    weighted = result["scorecard"]["weighted_pass_rate"]["rate"]
    # With --json, stdout carries only the JSON document; the summary moves to stderr.
    summary = sys.stderr if args.json else sys.stdout
    print(f"Wrote {(output / 'site-audit.json').as_posix()}, report.md and report.html ({result['crawl']['pages_audited']} page(s), {len(plan)} problem(s), weighted check pass rate {'not measured' if weighted is None else f'{weighted * 100:.0f}%'}; no opaque score).", file=summary)
    if plan:
        print(f"Fix first: [{plan[0]['priority']}] {plan[0]['title']} ({plan[0]['check_id']})", file=summary)
    if args.json:
        print(json.dumps(result, indent=2, ensure_ascii=False))
    if args.fail_on and any(P_ORDER[item["priority"]] <= P_ORDER[args.fail_on] for item in plan):
        return 1
    return 0


def _run_llms_generate(args: argparse.Namespace) -> int:
    from od_crawl import page_titles, run_site_audit
    from od_llms import generate_llms

    if _is_url(args.target):
        source: Any = _remote(args)
        start = args.target
    else:
        if not args.base_url:
            raise AuditError("a local directory needs --base-url")
        source, start = LocalSource(Path(args.target).expanduser(), args.base_url), args.base_url
    result = run_site_audit(source, start, max_pages=args.max_pages, check_hosts=False)
    pages = page_titles(result)
    if not pages:
        raise AuditError("no page returned 200, so there is nothing to list")
    home = pages[0]
    name = args.name or home["title"] or urllib.parse.urlsplit(start).hostname or "Site"
    text = generate_llms(name, args.summary or home["description"], pages)
    Path(args.output).expanduser().write_text(text, encoding="utf-8", newline="\n")
    print(f"Wrote {args.output} ({len(pages)} page(s)). llms.txt is optional; Google Search does not use it. Review the file before you publish it.")
    return 0


def _run_schema_generate(args: argparse.Namespace) -> int:
    from od_schema import generate, render

    values: dict[str, Any] = {}
    for item in args.set:
        key, sep, value = item.partition("=")
        if not sep or not key.strip():
            raise AuditError(f"--set needs FIELD=VALUE, got {item!r}")
        values[key.strip()] = value
    try:
        doc, unfilled = generate(args.type, values, site=args.site, drop_unfilled=args.drop_unfilled)
    except ValueError as exc:
        raise AuditError(str(exc)) from exc
    if unfilled and not args.allow_placeholders:
        print("Not written. You have not supplied these fields (template examples are never emitted as facts):", file=sys.stderr)
        for path in unfilled:
            print(f"  --set {path}=...", file=sys.stderr)
        print("Supply them, or pass --drop-unfilled to leave them out. Use only facts the page shows.", file=sys.stderr)
        return 1
    text = render(doc, html=args.html)
    if args.output:
        Path(args.output).expanduser().write_text(text, encoding="utf-8", newline="\n")
        print(f"Wrote {args.output}" + (f" with {len(unfilled)} placeholder(s) left" if unfilled else ""))
    else:
        sys.stdout.write(text)
    return 0


def dispatch(args: argparse.Namespace) -> int | None:
    """Run a site toolkit command. Returns None when the command is not one of ours."""
    command = args.command
    if command not in SITE_COMMANDS:
        return None
    if command in {"site", "page"}:
        return _run_site(args, single=command == "page")
    if command == "doctor":
        from od_doctor import main as doctor_main

        return doctor_main(network=args.network, as_json=args.json)
    if command == "robots":
        from od_robots import robots_checks

        page = _read(args.target, args, "robots.txt")
        checks, info = robots_checks(page.text if page.ok else None, page.status, page.final_url, args.path)
        return _emit(args, checks, {"robots": info})
    if command == "llms" and args.llms_command == "generate":
        return _run_llms_generate(args)
    if command == "llms":
        from od_llms import LINK_RE, llms_checks

        page = _read(args.target, args, "llms.txt")
        if not page.ok or not page.text.strip():
            print(f"No llms.txt at {page.final_url} (HTTP {page.status}). It is optional and Google Search does not use it, so nothing fails.")
            return 0
        statuses = None
        if args.check_links:
            source, statuses = _remote(args), {}
            links = [match.group(2) for line in page.text.splitlines() if (match := LINK_RE.match(line))]
            for link in [link for link in dict.fromkeys(links) if _is_url(link)][:50]:
                try:
                    hit = source.fetch(link)
                    statuses[link] = hit.redirects[0]["status"] if hit.redirects else hit.status
                except AuditError:
                    statuses[link] = None  # not measured; llms_checks leaves it out
        checks, info = llms_checks(page.text, page.final_url, content_type=page.headers.get("content-type"), old_hosts=args.old_host, statuses=statuses)
        return _emit(args, checks, {"llms": info})
    if command == "sitemap":
        from od_sitemap import collect_sitemaps, sitemap_checks

        if _is_url(args.target):
            files, site = collect_sitemaps(_remote(args), [args.target]), args.site or origin_of(args.target) + "/"
        else:
            if not args.site:
                raise AuditError("a local sitemap file needs --site with the site URL")
            page = _read(args.target, args)
            files, site = [{"url": page.url, "status": 200, "text": page.text, "content_type": None}], args.site
        checks, info = sitemap_checks(files, site, old_hosts=args.old_host)
        return _emit(args, checks, {"sitemap": {"files": info["files"], "url_count": len(info["urls"])}})
    if command == "hosts":
        from od_hosts import host_checks

        if not _is_url(args.canonical_url):
            raise AuditError("hosts needs the canonical http(s) URL")
        return _emit(args, host_checks(_remote(args), args.canonical_url, old_hosts=args.old_host, paths=["/"] + [path for path in args.path if path != "/"]))
    if command == "headers":
        from od_headers import header_checks

        page = _remote(args).fetch(args.url)
        return _emit(args, header_checks(page.final_url, page.headers))
    if command == "schema" and args.schema_command == "list":
        from od_schema import template_names

        print("\n".join(template_names()))
        return 0
    if command == "schema" and args.schema_command == "generate":
        return _run_schema_generate(args)
    if command == "schema":
        from od_schema import schema_checks

        page = _read(args.target, args)
        url = args.url or (page.final_url if _is_url(args.target) else None)
        if not url:
            raise AuditError("a local HTML file needs --url with the address it is deployed at")
        return _emit(args, schema_checks(page.text, url, old_hosts=args.old_host, is_home=args.home))
    if command == "psi":
        from od_psi import fetch_psi, psi_checks

        checks, summary = psi_checks(fetch_psi(args.url, strategy=args.strategy, key=args.key or os.environ.get("PAGESPEED_API_KEY")), args.url, args.strategy)
        code = _emit(args, checks, {"performance": summary})
        if not args.json:
            print("Lab (one simulated load, not used for checks): " + json.dumps(summary["lab"]))
        return code
    return 2

