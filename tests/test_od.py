from __future__ import annotations

import importlib.util
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("od", ROOT / "scripts" / "od.py")
assert SPEC and SPEC.loader
od = importlib.util.module_from_spec(SPEC)
sys.modules["od"] = od
SPEC.loader.exec_module(od)


class OrganicDiscoveryAuditorTests(unittest.TestCase):
    def setUp(self) -> None:
        self.old_cwd = Path.cwd()
        os.chdir(ROOT)

    def tearDown(self) -> None:
        os.chdir(self.old_cwd)

    def test_offline_fixture_matches_committed_outputs(self) -> None:
        target = "examples/sample-site/site/index.html"
        with tempfile.TemporaryDirectory() as temp_dir:
            exit_code = od.main(["audit", target, "--output", temp_dir])
            self.assertEqual(exit_code, 0)
            for name in ("audit.json", "work-orders.json", "report.md"):
                generated = Path(temp_dir, name).read_text(encoding="utf-8")
                expected = (ROOT / "examples" / "sample-site" / "expected" / name).read_text(encoding="utf-8")
                self.assertEqual(generated, expected, name)

    def test_fixture_exposes_required_failure_classes_without_score(self) -> None:
        document = od.load_target(
            "examples/sample-site/site/index.html",
            timeout=1,
            max_bytes=od.DEFAULT_MAX_BYTES,
            max_redirects=od.DEFAULT_MAX_REDIRECTS,
            user_agent=od.DEFAULT_USER_AGENT,
        )
        audit, work_orders, _report = od.audit_document(document)
        codes = {finding["code"] for finding in audit["findings"]}
        required = {
            "canonical.local_fixture_mismatch",
            "robots.ai_search_blocked",
            "rendering.javascript_only_risk",
            "schema.visible_mismatch",
            "claims.provenance_gap",
            "manipulation.hidden_instruction",
            "sitemap.target_missing",
        }
        self.assertTrue(required.issubset(codes), required - codes)
        self.assertIsNone(audit["summary"]["opaque_score"])
        for stage in ("activation", "retrieval", "context_allocation", "source_selection", "absorption", "behavior"):
            self.assertEqual(audit["stages"][stage]["status"], "unknown")
        self.assertTrue(work_orders)
        for order in work_orders:
            self.assertTrue(order["acceptance"])
            self.assertTrue(order["rollback"])

    def test_private_and_non_http_targets_are_rejected(self) -> None:
        for url in ("http://127.0.0.1/", "http://[::1]/", "file:///etc/passwd", "ftp://example.com/file"):
            with self.subTest(url=url), self.assertRaises(od.AuditError):
                od.validate_public_url(url)

    def test_dns_result_with_any_non_public_address_is_rejected(self) -> None:
        public = (od.socket.AF_INET, od.socket.SOCK_STREAM, 6, "", ("93.184.216.34", 443))
        private = (od.socket.AF_INET, od.socket.SOCK_STREAM, 6, "", ("10.0.0.8", 443))
        with mock.patch.object(od.socket, "getaddrinfo", return_value=[public, private]):
            with self.assertRaises(od.AuditError):
                od.validate_public_url("https://example.com/")
        with mock.patch.object(od.socket, "getaddrinfo", return_value=[public]):
            parsed, addresses = od.validate_public_url("https://example.com/")
            self.assertEqual(parsed.hostname, "example.com")
            self.assertEqual(addresses[0].ip, "93.184.216.34")

    def _audit_local(self, html: str, url: str | None) -> list[dict]:
        with tempfile.TemporaryDirectory() as temp_dir:
            page = Path(temp_dir, "page.html")
            page.write_text(html, encoding="utf-8")
            document = od.load_target(str(page), deployed_url=url)
            audit, _orders, _report = od.audit_document(document)
        return audit["findings"]

    def test_canonical_on_another_host_is_a_blocker(self) -> None:
        html = '<html lang="en"><head><title>T</title><link rel="canonical" href="https://old.example/"></head><body><h1>T</h1></body></html>'
        codes = {row["code"]: row["priority"] for row in self._audit_local(html, "https://new.example/")}
        self.assertEqual(codes.get("canonical.cross_host"), "P0")
        self.assertNotIn("canonical.mismatch", codes)
        www = '<html lang="en"><head><title>T</title><link rel="canonical" href="https://www.new.example/about"></head><body><h1>T</h1></body></html>'
        codes = {row["code"] for row in self._audit_local(www, "https://new.example/")}
        self.assertNotIn("canonical.cross_host", codes)
        self.assertIn("canonical.mismatch", codes)
        codes = {row["code"] for row in self._audit_local(html, None)}
        self.assertNotIn("canonical.cross_host", codes)

    def test_url_flag_only_accepts_http_for_local_files(self) -> None:
        with self.assertRaises(od.AuditError):
            od.load_target("examples/sample-site/site/index.html", deployed_url="file:///etc/passwd")
        with self.assertRaises(od.AuditError):
            od.load_target("https://example.com/", deployed_url="https://example.com/")

    def test_decorative_empty_alt_is_not_flagged(self) -> None:
        html = '<html lang="en"><head><title>T</title></head><body><h1>T</h1><img src="a.webp" alt=""><img src="b.webp"></body></html>'
        alt = [row for row in self._audit_local(html, None) if row["code"] == "images.alt_missing"]
        self.assertEqual(len(alt), 1)
        self.assertEqual(alt[0]["evidence"]["examples"], [{"src": "b.webp", "alt": None}])

    def test_jsonld_graph_and_invalid_blocks_are_handled(self) -> None:
        documents, errors = od.parse_json_ld(
            [
                '{"@context":"https://schema.org","@graph":[{"@type":"Product","name":"Example"}]}',
                "{not-json}",
            ]
        )
        self.assertEqual(od.json_ld_types(documents), ["Product"])
        self.assertEqual(len(errors), 1)
        values = od.important_schema_values(documents)
        self.assertIn({"field": "name", "value": "Example"}, values)

    def test_html_sitemap_response_reports_routing_failure(self) -> None:
        document = od.load_target(
            "examples/sample-site/site/index.html",
            timeout=1,
            max_bytes=od.DEFAULT_MAX_BYTES,
            max_redirects=od.DEFAULT_MAX_REDIRECTS,
            user_agent=od.DEFAULT_USER_AGENT,
        )
        document.sitemap_text = "<!doctype html><html><body>SPA shell</body></html>"
        document.sitemap_source = "https://example.com/sitemap.xml"
        document.sitemap_status = 200
        document.sitemap_content_type = "text/html; charset=utf-8"

        audit, work_orders, _report = od.audit_document(document)
        findings = {finding["code"]: finding for finding in audit["findings"]}
        self.assertIn("sitemap.html_response", findings)
        self.assertNotIn("sitemap.invalid", findings)
        finding = findings["sitemap.html_response"]
        self.assertIn("catch-all", finding["detail"])
        self.assertIn("route the sitemap URL", " ".join(finding["change"]))
        order = next(order for order in work_orders if finding["id"] in order["source_finding_ids"])
        self.assertIn("catch-all", " ".join(order["change"]))

    def test_expected_json_contract_is_valid(self) -> None:
        audit = json.loads((ROOT / "examples/sample-site/expected/audit.json").read_text(encoding="utf-8"))
        orders = json.loads((ROOT / "examples/sample-site/expected/work-orders.json").read_text(encoding="utf-8"))
        self.assertEqual(audit["schema_version"], od.SCHEMA_VERSION)
        self.assertEqual(audit["tool"]["version"], od.AUDITOR_VERSION)
        self.assertEqual(len(orders), audit["summary"]["finding_count"])


class SameUrlBadPortTests(unittest.TestCase):
    def test_bad_port_is_not_the_same_url(self) -> None:
        from od_audit import _same_url
        self.assertFalse(_same_url("https://site.test:abc/p", "https://site.test/p"))
        self.assertTrue(_same_url("https://site.test/p/", "https://site.test/p"))


if __name__ == "__main__":
    unittest.main()
