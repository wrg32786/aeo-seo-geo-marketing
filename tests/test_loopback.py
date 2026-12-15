"""End-to-end run of the real fetcher against a server on 127.0.0.1.

The URL policy refuses loopback, so the resolver is patched to hand back the
test server's address. Everything after that (socket, request line, redirects,
headers, crawl, reports) is the production path. Nothing leaves the machine.
"""
from __future__ import annotations

import contextlib
import http.server
import io
import json
import socket
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

import _support
import od
import od_fetch

SITE = _support.ROOT / "examples" / "sample-multipage" / "site"


class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self, *_args) -> None:
        pass

    def do_GET(self) -> None:
        host = self.headers.get("Host", "").split(":")[0]
        port = self.server.server_address[1]
        if host == "www.new.example":  # the www form redirects permanently, path kept
            return self._redirect(301, f"http://new.example:{port}{self.path}")
        if host == "old.example" and self.path == "/about":  # the old host drops the path
            return self._redirect(302, f"http://new.example:{port}/")
        path = self.path.split("?")[0].strip("/")
        for candidate in (SITE / (path or "index.html"), SITE / f"{path}.html"):
            if path.count("..") == 0 and candidate.is_file():
                body = candidate.read_bytes()
                kind = {".html": "text/html; charset=utf-8", ".xml": "application/xml", ".txt": "text/plain"}.get(candidate.suffix, "text/html")
                self.send_response(200)
                self.send_header("Content-Type", kind)
                self.send_header("Content-Length", str(len(body)))
                self.send_header("X-Content-Type-Options", "nosniff")
                self.end_headers()
                self.wfile.write(body)
                return
        self.send_response(404)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def _redirect(self, status: int, location: str) -> None:
        self.send_response(status)
        self.send_header("Location", location)
        self.send_header("Content-Length", "0")
        self.end_headers()


class LoopbackEndToEndTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        cls.port = cls.server.server_address[1]
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.server.shutdown()
        cls.server.server_close()

    def run_cli(self, *argv: str) -> tuple[int, str]:
        address = od_fetch.ResolvedAddress(socket.AF_INET, ("127.0.0.1", self.port), "127.0.0.1")
        out = io.StringIO()
        with mock.patch.object(od_fetch, "resolve_public_host", return_value=[address]), contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            code = od.main([*argv, "--delay", "0"])
        return code, out.getvalue()

    def test_site_command_over_real_http(self) -> None:
        base = f"http://new.example:{self.port}/"
        with tempfile.TemporaryDirectory() as folder:
            code, out = self.run_cli("site", base, "--old-host", "old.example", "--output", folder)
            self.assertEqual(code, 0, out)
            result = json.loads(Path(folder, "site-audit.json").read_text(encoding="utf-8"))
        self.assertEqual(result["target"]["source"], "remote")
        # The sitemap and one link use https URLs with no port; this plain-http server cannot answer those, so they stay unknown.
        served = {page["url"]: page["status"] for page in result["pages"] if f":{self.port}/" in page["url"]}
        self.assertEqual(sorted(served), [base, base + "about", base + "blog/first-post", base + "pricing"])
        self.assertEqual(set(served.values()), {200})
        self.assertEqual({page["status"] for page in result["pages"] if f":{self.port}/" not in page["url"]}, {None})
        rows = {(row["id"], row["url"]): row for row in result["checks"]}
        self.assertEqual(rows[("hosts.www_apex", f"http://www.new.example:{self.port}/")]["status"], "pass")
        old = rows[("hosts.old_host", "http://old.example/")]
        self.assertEqual((old["status"], old["priority"], old["evidence"]["final_status"]), ("fail", "P0", 200), "the old host serves its own 200")
        self.assertEqual(rows[("hosts.old_host", "https://old.example/")]["status"], "unknown", "no TLS on the test server, so not measured")
        self.assertEqual(rows[("headers.nosniff", base)]["status"], "pass")
        self.assertEqual(rows[("transport.https", base)]["status"], "fail")
        self.assertEqual(result["action_plan"][0]["check_id"], "hosts.old_host")
        self.assertTrue(result["llms"]["present"])

    def test_hosts_robots_sitemap_and_headers_commands(self) -> None:
        base = f"http://new.example:{self.port}/"
        code, out = self.run_cli("hosts", base, "--old-host", "old.example", "--path", "/about", "--json")
        got = {row["url"]: row for row in json.loads(out)["checks"]}
        self.assertEqual(code, 1)
        self.assertEqual(got[f"http://www.new.example:{self.port}/about"]["status"], "pass", "301 that keeps the path")
        dropped = got["http://old.example/about"]
        self.assertEqual((dropped["status"], dropped["evidence"]["redirects"][0]["status"]), ("fail", 302))
        self.assertIn("somewhere else", dropped["title"], "the old host drops the path")
        code, out = self.run_cli("robots", base, "--json")
        policy = {row["crawler"]: row["allowed"] for row in json.loads(out)["robots"]["policy"]}
        self.assertEqual((code, policy["PerplexityBot"], policy["GPTBot"], policy["OAI-SearchBot"]), (1, False, False, True))
        code, out = self.run_cli("sitemap", base + "sitemap.xml", "--old-host", "old.example")
        self.assertEqual(code, 1)
        self.assertIn("sitemap.cross_host", out)
        code, out = self.run_cli("llms", "validate", base, "--check-links")
        self.assertNotIn("llms.links_resolve", out, "the https links cannot be fetched here, so they stay unmeasured")
        code, out = self.run_cli("headers", base)
        self.assertIn("PASS       headers.nosniff", out)


if __name__ == "__main__":
    unittest.main()
