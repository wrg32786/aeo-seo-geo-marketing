from __future__ import annotations

import unittest

import _support
from od_hosts import host_checks, variants
from od_source import LocalSource

CANON = "https://new.example/"


def hop(src: str, dst: str, status: int = 301) -> dict:
    return {"from": src, "to": dst, "status": status, "reason": ""}


class HostConsolidationTests(unittest.TestCase):
    def test_variants_cover_http_www_and_old_hosts(self) -> None:
        urls = [row["url"] for row in variants(CANON, ["old.example", "https://www.new.example/"], ["/", "/about"])]
        self.assertEqual(urls[:4], ["http://new.example/", "https://www.new.example/", "https://old.example/", "http://old.example/"])
        self.assertIn("https://old.example/about", urls)
        self.assertEqual(len(urls), 12, "the www form of the canonical host is not an old host")
        self.assertIn("https://www.old.example/about", urls, "the www twin of an old host is tested too")
        twins = [row["url"] for row in variants(CANON, ["www.old.example", "old.example"])]
        self.assertEqual(twins.count("https://old.example/"), 1, "naming both forms does not test either twice")
        self.assertEqual(variants("https://www.site.test/")[1]["url"], "https://site.test/")

    def test_old_host_that_still_serves_200_is_p0(self) -> None:
        source = _support.FakeSource({
            "http://new.example/": _support.page("http://new.example/", final=CANON, redirects=[hop("http://new.example/", CANON)]),
            "https://www.new.example/": _support.page("https://www.new.example/", "<html>copy</html>"),
            "https://old.example/": _support.page("https://old.example/", "<html>old copy</html>"),
            "http://old.example/": _support.page("http://old.example/", final="https://old.example/", redirects=[hop("http://old.example/", "https://old.example/")]),
        })
        rows = host_checks(source, CANON, old_hosts=["old.example"])
        got = {row["url"]: (row["status"], row["priority"]) for row in rows}
        self.assertEqual(got["http://new.example/"], ("pass", None))
        self.assertEqual(got["https://www.new.example/"], ("fail", "P1"))
        self.assertEqual(got["https://old.example/"], ("fail", "P0"))
        self.assertEqual(got["http://old.example/"], ("fail", "P1"), "redirects, but to the old host")
        self.assertTrue(all(row["category"] == "hosts" for row in rows))

    def test_temporary_redirects_chains_dead_hosts_and_dns_failures(self) -> None:
        chain = [hop("https://old.example/", "https://a.example/"), hop("https://a.example/", "https://b.example/"), hop("https://b.example/", CANON)]
        source = _support.FakeSource({
            "http://new.example/": _support.page("http://new.example/", final=CANON, redirects=[hop("http://new.example/", CANON, 302)]),
            "https://old.example/": _support.page("https://old.example/", final=CANON, redirects=chain),
            "http://old.example/": _support.page("http://old.example/", status=404),
        })
        got = {row["url"]: row for row in host_checks(source, CANON, old_hosts=["old.example"])}
        self.assertEqual((got["http://new.example/"]["status"], got["http://new.example/"]["priority"]), ("fail", "P2"))
        self.assertEqual((got["https://old.example/"]["status"], got["https://old.example/"]["priority"]), ("fail", "P3"))
        self.assertEqual((got["http://old.example/"]["status"], got["http://old.example/"]["priority"]), ("fail", "P1"))
        self.assertEqual(got["https://www.new.example/"]["status"], "unknown", "no DNS record is unknown, not a failure")

    def test_path_must_be_preserved(self) -> None:
        source = _support.FakeSource({"https://old.example/about": _support.page("https://old.example/about", final=CANON, redirects=[hop("https://old.example/about", CANON)])})
        got = {row["url"]: row for row in host_checks(source, CANON, old_hosts=["old.example"], paths=["/about"])}
        self.assertEqual(got["https://old.example/about"]["status"], "fail")
        self.assertIn("somewhere else", got["https://old.example/about"]["title"])

    def test_pass_title_names_the_path_that_was_tested(self) -> None:
        source = _support.FakeSource({"https://old.example/about": _support.page("https://old.example/about", final=CANON + "about", redirects=[hop("https://old.example/about", CANON + "about")])})
        got = {row["url"]: row for row in host_checks(source, CANON, old_hosts=["old.example"], paths=["/about"])}
        self.assertEqual(got["https://old.example/about"]["status"], "pass")
        self.assertIn("/about", got["https://old.example/about"]["title"])

    def test_local_source_leaves_redirects_unknown(self) -> None:
        source = LocalSource(_support.ROOT / "examples" / "sample-multipage" / "site", CANON)
        self.assertEqual({row["status"] for row in host_checks(source, CANON, old_hosts=["old.example"])}, {"unknown"})

    def test_paths_get_a_leading_slash_and_a_bad_port_is_an_input_error(self) -> None:
        from od_fetch import AuditError

        self.assertIn("https://www.new.example/pricing", [row["url"] for row in variants(CANON, paths=["pricing"])])
        with self.assertRaises(AuditError):
            variants("https://new.example:99999/")


if __name__ == "__main__":
    unittest.main()
