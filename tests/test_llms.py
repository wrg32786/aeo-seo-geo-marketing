from __future__ import annotations

import unittest

import _support
from od_llms import generate_llms, llms_checks, parse_llms

GOOD = """\
# Field Notes

> A weekly letter.

## Pages

- [About](https://new.example/about): who writes it
- [Pricing](https://new.example/pricing)
"""


class LlmsTests(unittest.TestCase):
    def test_valid_file_passes_and_is_summarized(self) -> None:
        checks, info = llms_checks(GOOD, "https://new.example/llms.txt", content_type="text/plain")
        self.assertFalse([row for row in checks if row["status"] == "fail"])
        self.assertTrue(info["valid"])
        self.assertEqual((info["title"], info["link_count"]), ("Field Notes", 2))

    def test_html_catch_all_is_reported_once(self) -> None:
        checks, info = llms_checks("<!doctype html><html><body>app</body></html>", "https://new.example/llms.txt", content_type="text/html")
        self.assertEqual([row["id"] for row in checks], ["llms.html_response"])
        self.assertEqual(checks[0]["status"], "fail")
        self.assertFalse(info["valid"])

    def test_structure_problems_are_named(self) -> None:
        text = "Intro line\n# One\n# Two\n\n## Docs\n\n- plain item\n- [Rel](/docs)\n- [Old](https://old.example/x)\n"
        rows = _support.by_id(llms_checks(text, "https://new.example/llms.txt", old_hosts=["old.example"])[0])
        self.assertEqual(rows["llms.h1"]["status"], "fail")
        self.assertEqual(rows["llms.link_format"]["status"], "fail")
        self.assertEqual(rows["llms.link_format"]["evidence"]["not_absolute"], ["/docs"])
        self.assertEqual(rows["llms.old_host_links"]["status"], "fail")
        self.assertEqual(rows["llms.summary"]["status"], "review")

    def test_link_statuses_are_only_judged_when_measured(self) -> None:
        rows = _support.by_id(llms_checks(GOOD, "u")[0])
        self.assertNotIn("llms.links_resolve", rows)
        statuses = {"https://new.example/about": 200, "https://new.example/pricing": 301}
        rows = _support.by_id(llms_checks(GOOD, "u", statuses=statuses)[0])
        self.assertEqual(rows["llms.links_resolve"]["status"], "fail")
        self.assertEqual(rows["llms.links_resolve"]["evidence"]["statuses"], {"https://new.example/pricing": 301})

    def test_generated_file_round_trips_and_invents_nothing(self) -> None:
        pages = [
            {"url": "https://new.example/", "title": "Field Notes", "description": "A weekly letter."},
            {"url": "https://new.example/blog/one", "title": "One [draft]", "description": None},
            {"url": "https://new.example/blog/two", "title": None, "description": ""},
            {"url": "https://new.example/", "title": "dup", "description": "dup"},
        ]
        text = generate_llms("Field Notes", "A weekly letter.", pages)
        parsed = parse_llms(text)
        self.assertEqual(parsed["title"], "Field Notes")
        self.assertEqual([section["title"] for section in parsed["sections"]], ["Pages", "Blog"])
        self.assertIn("- [One (draft)](https://new.example/blog/one)\n", text)
        self.assertIn("- [/blog/two](https://new.example/blog/two)\n", text)
        self.assertNotIn("dup", text)
        self.assertFalse([row for row in llms_checks(text, "https://new.example/llms.txt")[0] if row["status"] == "fail"])

    def test_a_link_that_could_not_be_fetched_is_not_reported_broken(self) -> None:
        rows = _support.by_id(llms_checks(GOOD, "u", statuses={"https://new.example/about": None, "https://new.example/pricing": 200})[0])
        self.assertEqual(rows["llms.links_resolve"]["status"], "pass")
        self.assertEqual(rows["llms.links_resolve"]["evidence"], {"checked": 1})
        self.assertNotIn("llms.links_resolve", _support.by_id(llms_checks(GOOD, "u", statuses={"https://new.example/about": None})[0]))
        rows = _support.by_id(llms_checks("# T\n\n## S\n\n- [bad](http://[oops)\n", "u", old_hosts=["old.example"])[0])
        self.assertEqual(rows["llms.old_host_links"]["status"], "pass", "a malformed link must not crash the check")


if __name__ == "__main__":
    unittest.main()
