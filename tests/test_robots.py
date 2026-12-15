from __future__ import annotations

import unittest

import _support
from od_robots import allowed, parse_robots, robots_checks

ROBOTS = """\
# comment
User-agent: *
Disallow: /private
Allow: /private/press
Disallow: /*.pdf$

User-agent: GPTBot
User-agent: CCBot
Disallow: /

User-agent: OAI-SearchBot
Disallow: /

Sitemap: https://example.org/sitemap.xml
"""


class RobotsTests(unittest.TestCase):
    def test_longest_match_and_wildcards_follow_rfc_9309(self) -> None:
        rules = parse_robots(ROBOTS)
        self.assertTrue(allowed(rules, "Googlebot", "/"))
        self.assertFalse(allowed(rules, "Googlebot", "/private/x"))
        self.assertTrue(allowed(rules, "Googlebot", "/private/press/kit"))
        self.assertFalse(allowed(rules, "Googlebot", "/files/a.pdf"))
        self.assertTrue(allowed(rules, "Googlebot", "/files/a.pdf?x=1"))
        self.assertFalse(allowed(rules, "GPTBot", "/"))
        self.assertFalse(allowed(rules, "ccbot", "/anything"))
        self.assertEqual(rules["sitemaps"], ["https://example.org/sitemap.xml"])

    def test_specific_group_replaces_the_star_group(self) -> None:
        rules = parse_robots("User-agent: *\nDisallow: /\n\nUser-agent: Googlebot\nAllow: /\n")
        self.assertTrue(allowed(rules, "Googlebot", "/"))
        self.assertFalse(allowed(rules, "bingbot", "/"))

    def test_ai_search_block_fails_and_training_block_does_not(self) -> None:
        checks, info = robots_checks(ROBOTS, 200, "https://example.org/robots.txt")
        rows = _support.by_id(checks)
        self.assertEqual(rows["robots.ai_search.oai-searchbot"]["status"], "fail")
        self.assertEqual(rows["robots.ai_search.oai-searchbot"]["priority"], "P1")
        self.assertEqual(rows["robots.ai_search.perplexitybot"]["status"], "pass")
        self.assertEqual(rows["robots.search.googlebot"]["status"], "pass")
        self.assertFalse([row for row in checks if "gptbot" in row["id"]], "training crawlers must not produce checks")
        policy = {row["crawler"]: row for row in info["policy"]}
        self.assertFalse(policy["GPTBot"]["allowed"])
        self.assertEqual(policy["GPTBot"]["role"], "training")
        self.assertTrue(policy["ClaudeBot"]["allowed"])

    def test_missing_server_error_and_unreachable_robots(self) -> None:
        checks, info = robots_checks(None, 404, "https://example.org/robots.txt")
        self.assertTrue(all(row["status"] == "pass" for row in checks), "no robots.txt allows everything")
        self.assertTrue(all(row["allowed"] for row in info["policy"]))
        checks, _info = robots_checks(None, 503, "https://example.org/robots.txt")
        self.assertEqual((checks[0]["status"], checks[0]["priority"]), ("fail", "P0"))
        checks, info = robots_checks(None, None, "https://example.org/robots.txt")
        self.assertEqual(checks[0]["status"], "unknown")
        self.assertTrue(all(row["allowed"] is None for row in info["policy"]), "unknown must stay unknown")

    def test_blanket_disallow_blocks_search_at_p0(self) -> None:
        checks, _info = robots_checks("User-agent: *\nDisallow: /\n", 200, "https://example.org/robots.txt")
        rows = _support.by_id(checks)
        self.assertEqual((rows["robots.search.googlebot"]["status"], rows["robots.search.googlebot"]["priority"]), ("fail", "P0"))
        self.assertEqual(rows["robots.ai_user_fetch"]["status"], "review")
        self.assertEqual(rows["robots.sitemap_directive"]["status"], "fail")

    def test_other_records_do_not_split_a_user_agent_group(self) -> None:
        rules = parse_robots("User-agent: Googlebot\nCrawl-delay: 5\nUser-agent: bingbot\nDisallow: /\n")
        self.assertFalse(allowed(rules, "Googlebot", "/"), "RFC 9309: Crawl-delay must not end the group")
        self.assertFalse(allowed(rules, "bingbot", "/"))
        rules = parse_robots("User-agent: *\nDisallow: /*?\n")
        self.assertFalse(allowed(rules, "Anybot", "/?replytocom=5"))
        self.assertTrue(allowed(rules, "Anybot", "/page"))


if __name__ == "__main__":
    unittest.main()
