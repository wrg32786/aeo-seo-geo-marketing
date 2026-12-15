from __future__ import annotations

import unittest

import _support  # noqa: F401
import od
from od_checks import CATEGORIES, WEIGHTS, action_plan, check, from_audit, scorecard


class ScorecardTests(unittest.TestCase):
    def test_weights_sum_to_100(self) -> None:
        self.assertEqual(sum(WEIGHTS.values()), 100)
        self.assertEqual(len({cid for cid, _label, _weight in CATEGORIES}), len(CATEGORIES))

    def test_pass_rate_ignores_review_and_unknown(self) -> None:
        checks = [
            check("a", "crawl_index", "pass", "t"), check("b", "crawl_index", "pass", "t"), check("c", "crawl_index", "pass", "t"),
            check("d", "crawl_index", "fail", "t", priority="P1"), check("e", "crawl_index", "unknown", "t"), check("f", "crawl_index", "review", "t"),
            check("g", "images", "fail", "t", priority="P3"), check("h", "performance", "unknown", "t"),
        ]
        card = scorecard(checks)
        rows = {row["id"]: row for row in card["categories"]}
        self.assertEqual(rows["crawl_index"]["pass_rate"], {"rate": 0.75, "numerator": 3, "denominator": 4})
        self.assertEqual((rows["crawl_index"]["review"], rows["crawl_index"]["unknown"]), (1, 1))
        self.assertEqual(rows["images"]["pass_rate"]["rate"], 0.0)
        self.assertEqual(rows["performance"]["pass_rate"], {"rate": None, "numerator": 0, "denominator": 0})
        weighted = card["weighted_pass_rate"]
        self.assertEqual(weighted["weight_measured"], 30)
        self.assertEqual(weighted["rate"], round((0.75 * 25 + 0.0 * 5) / 30, 4))
        self.assertIn("performance", weighted["categories_not_measured"])

    def test_nothing_measured_gives_null_not_zero(self) -> None:
        card = scorecard([check("a", "hosts", "unknown", "t")])
        self.assertIsNone(card["weighted_pass_rate"]["rate"])
        self.assertEqual(card["weighted_pass_rate"]["weight_measured"], 0)

    def test_unknown_category_or_status_is_a_bug(self) -> None:
        with self.assertRaises(ValueError):
            check("x", "vibes", "pass", "t")
        with self.assertRaises(ValueError):
            check("x", "hosts", "maybe", "t")

    def test_action_plan_orders_by_priority_then_weight_then_reach(self) -> None:
        checks = [
            check("img", "images", "fail", "img", url="u1", priority="P0"),
            check("crawl", "crawl_index", "fail", "crawl", url="u1", priority="P0"),
            check("title", "on_page", "fail", "title", url="u1", priority="P2"),
            check("desc", "on_page", "fail", "desc", url="u1", priority="P2"),
            check("desc", "on_page", "fail", "desc", url="u2", priority="P1"),
            check("ok", "on_page", "pass", "ok", url="u1"),
            check("maybe", "on_page", "review", "maybe", url="u1", priority="P0"),
        ]
        plan = action_plan(checks)
        self.assertEqual([item["check_id"] for item in plan], ["crawl", "img", "desc", "title"])
        self.assertEqual([item["rank"] for item in plan], [1, 2, 3, 4])
        self.assertEqual((plan[2]["priority"], plan[2]["affected_count"], plan[2]["urls"]), ("P1", 2, ["u1", "u2"]))

    def test_auditor_findings_become_named_checks(self) -> None:
        document = od.load_target(str(_support.ROOT / "examples" / "sample-site" / "site" / "index.html"))
        audit, _orders, _report = od.audit_document(document)
        checks = from_audit(audit)
        failed = {row["id"] for row in checks if row["status"] == "fail"}
        self.assertEqual(failed, {row["code"] for row in audit["findings"]}, "every finding is a failed check and nothing else is")
        rows = {row["id"]: row for row in checks}
        self.assertEqual(rows["canonical.cross_host"]["status"], "unknown", "no deployed URL, so host checks were not measured")
        self.assertEqual(rows["index.noindex"]["status"], "pass")
        self.assertEqual(rows["schema.visible_mismatch"]["evidence"], next(row["evidence"] for row in audit["findings"] if row["code"] == "schema.visible_mismatch"))
        self.assertIsNone(audit["summary"]["opaque_score"])


if __name__ == "__main__":
    unittest.main()
