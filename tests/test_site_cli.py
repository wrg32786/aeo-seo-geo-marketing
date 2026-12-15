from __future__ import annotations

import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import _support
import od
import od_site_cli

MULTI = _support.ROOT / "examples" / "sample-multipage" / "site"
SINGLE = _support.ROOT / "examples" / "sample-site" / "site"


def run(*argv: str) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = od.main([str(item) for item in argv])
    return code, out.getvalue(), err.getvalue()


class SiteCliTests(unittest.TestCase):
    def test_existing_commands_and_version_are_unchanged(self) -> None:
        parser = od.build_parser()
        choices = next(action for action in parser._actions if getattr(action, "choices", None)).choices
        for name in ("audit", "facts", "shelf", "wedge", "site", "page", "robots", "llms", "sitemap", "hosts", "headers", "schema", "psi", "doctor"):
            self.assertIn(name, choices)
        self.assertEqual(od.VERSION, "0.6.0")
        self.assertEqual(od.AUDITOR_VERSION, "0.4.0", "the audit artifact version is frozen")

    def test_doctor_passes_and_reports_json(self) -> None:
        code, out, _err = run("doctor", "--json")
        payload = json.loads(out)
        self.assertEqual(code, 0, payload)
        self.assertTrue(payload["ok"])
        rows = {row["name"]: row for row in payload["checks"]}
        self.assertEqual(rows["network"]["status"], "skip", "no network unless asked")
        self.assertEqual(rows["version"]["status"], "ok")
        with mock.patch.dict("os.environ", {"PAGESPEED_API_KEY": "SECRET-VALUE"}):
            _code, out, _err = run("doctor")
        self.assertNotIn("SECRET-VALUE", out)
        self.assertIn("PAGESPEED_API_KEY is set", out)

    def test_page_command_on_a_local_file(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            code, out, _err = run("page", SINGLE / "index.html", "--url", "https://example.test/", "--output", folder)
            self.assertEqual(code, 0)
            self.assertIn("Fix first: [P0]", out)
            result = json.loads(Path(folder, "site-audit.json").read_text(encoding="utf-8"))
            self.assertEqual(result["crawl"]["pages_audited"], 1)
            ids = {item["check_id"] for item in result["action_plan"]}
            self.assertIn("manipulation.hidden_instruction", ids)
            self.assertIn("robots.ai_search.oai-searchbot", ids, "the sibling robots.txt is read")
            self.assertTrue(Path(folder, "report.html").read_text(encoding="utf-8").startswith("<!doctype html>"))
            code, _out, _err = run("page", SINGLE / "index.html", "--url", "https://example.test/", "--output", folder, "--fail-on", "P0")
            self.assertEqual(code, 1)
        code, _out, err = run("page", SINGLE / "index.html", "--output", "unused")
        self.assertEqual(code, 2)
        self.assertIn("--url", err)

    def test_local_targets_fail_loudly_instead_of_auditing_a_404(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            code, out, _err = run("page", SINGLE / "index.html", "--url", "https://Example.TEST/", "--output", folder)
            self.assertEqual(code, 0)
            self.assertEqual(json.loads(Path(folder, "site-audit.json").read_text(encoding="utf-8"))["pages"][0]["status"], 200, "host case in --url must not turn the file into a 404")
            code, _out, err = run("site", MULTI, "--base-url", "https://user.example/project/", "--output", folder)
            self.assertEqual((code, "site root" in err), (2, True))
            code, _out, err = run("site", folder, "--base-url", "https://new.example/", "--output", folder)
            self.assertEqual((code, "no local file" in err), (2, True), "an empty folder is an input error")
        code, _out, err = run("hosts", "https://new.example:99999/")
        self.assertEqual(code, 2)

    def test_malformed_urls_in_a_page_never_crash_either_audit(self) -> None:
        html = ('<html lang="en"><head><title>T</title><link rel="canonical" href="http://[oops"><meta property="og:url" content="http://[x">'
                '<meta property="og:image" content="http://[y"><script type="application/ld+json">{"@context":"https://schema.org","@type":"Organization","name":"N","url":"http://[z"}</script>'
                '</head><body><h1>T</h1><a href="http://[oops">Subscribe</a><img src="http://[i"></body></html>')
        with tempfile.TemporaryDirectory() as folder:
            page = Path(folder, "p.html")
            page.write_text(html, encoding="utf-8")
            self.assertEqual(run("audit", page, "--url", "https://site.test/", "--output", Path(folder, "a"))[0], 0)
            self.assertEqual(run("page", page, "--url", "https://site.test/", "--old-host", "old.test", "--output", Path(folder, "b"))[0], 0)

    def test_site_command_needs_a_base_url_for_a_folder(self) -> None:
        code, _out, err = run("site", MULTI, "--output", "unused")
        self.assertEqual(code, 2)
        self.assertIn("--base-url", err)

    def test_single_purpose_commands_exit_1_on_failure(self) -> None:
        code, out, _err = run("robots", SINGLE / "robots.txt")
        self.assertEqual(code, 1)
        self.assertIn("robots.ai_search.oai-searchbot", out)
        code, out, _err = run("robots", MULTI / "robots.txt", "--json")
        self.assertEqual(code, 1)
        self.assertEqual(len(json.loads(out)["robots"]["policy"]), 16)
        code, out, _err = run("llms", "validate", MULTI / "llms.txt", "--old-host", "old.example")
        self.assertEqual(code, 1)
        self.assertIn("llms.old_host_links", out)
        code, out, _err = run("llms", "validate", MULTI / "llms.txt")
        self.assertEqual(code, 0)
        code, _out, err = run("sitemap", MULTI / "sitemap.xml")
        self.assertEqual((code, "--site" in err), (2, True))
        code, out, _err = run("sitemap", MULTI / "sitemap.xml", "--site", "https://new.example/", "--old-host", "old.example")
        self.assertEqual(code, 1)
        self.assertIn("FAIL    P0 sitemap.cross_host", out)
        code, out, _err = run("schema", "validate", MULTI / "index.html", "--url", "https://new.example/", "--home", "--old-host", "old.example")
        self.assertEqual(code, 1)
        self.assertIn("schema.url_host", out)
        code, _out, err = run("schema", "validate", MULTI / "index.html")
        self.assertEqual(code, 2)

    def test_schema_generate_refuses_unfilled_fields(self) -> None:
        code, out, err = run("schema", "generate", "organization", "--site", "https://new.example")
        self.assertEqual(code, 1)
        self.assertEqual(out, "")
        self.assertIn("--set name=...", err)
        code, out, _err = run("schema", "generate", "organization", "--site", "https://new.example", "--set", "name=Field Notes", "--drop-unfilled")
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out), {"@context": "https://schema.org", "@type": "Organization", "@id": "https://new.example/#organization", "name": "Field Notes", "url": "https://new.example/"})
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder, "org.html")
            code, _out, _err = run("schema", "generate", "organization", "--allow-placeholders", "--html", "--output", target)
            self.assertEqual(code, 0)
            self.assertIn('<script type="application/ld+json">', target.read_text(encoding="utf-8"))
        self.assertEqual(run("schema", "generate", "nope")[0], 2)
        self.assertEqual(run("schema", "generate", "person", "--set", "broken")[0], 2)
        code, out, _err = run("schema", "list")
        self.assertEqual((code, len(out.split())), (0, 14))

    def test_llms_generate_from_a_local_folder(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder, "llms.txt")
            code, out, _err = run("llms", "generate", MULTI, "--base-url", "https://new.example/", "--output", target)
            self.assertEqual(code, 0)
            self.assertIn("optional", out)
            text = target.read_text(encoding="utf-8")
            self.assertTrue(text.startswith("# Field Notes: a weekly letter about small-team operations\n"))
            self.assertIn("- [Field Notes membership pricing](https://new.example/pricing)\n", text, "a page with no description gets no invented note")
            self.assertNotIn("/join", text, "error pages are not listed")
            self.assertEqual(run("llms", "validate", target)[0], 0)

    def test_remote_commands_go_through_the_bounded_fetcher(self) -> None:
        seen: list[str] = []

        def fake(self, url, *, max_redirects=None):
            seen.append(url)
            return _support.page(url, "User-agent: *\nDisallow: /\n", headers={"content-type": "text/plain"})

        with mock.patch.object(od_site_cli.RemoteSource, "fetch", fake):
            code, out, _err = run("robots", "https://site.test/some/page")
        self.assertEqual(seen, ["https://site.test/robots.txt"])
        self.assertEqual(code, 1)
        self.assertIn("FAIL    P0 robots.search.googlebot", out)
        code, _out, err = run("headers", "http://127.0.0.1/")
        self.assertEqual(code, 2)
        self.assertIn("non-public", err)
        code, _out, err = run("hosts", "not-a-url")
        self.assertEqual(code, 2)


if __name__ == "__main__":
    unittest.main()
