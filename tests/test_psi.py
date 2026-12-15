from __future__ import annotations

import unittest
from unittest import mock

import _support
import od_psi
from od_fetch import AuditError

URL = "https://new.example/"


def payload(lcp=2100, inp=180, cls=5, *, fallback: bool = False, origin_only: bool = False) -> dict:
    metrics = {
        "LARGEST_CONTENTFUL_PAINT_MS": {"percentile": lcp, "category": "FAST"},
        "INTERACTION_TO_NEXT_PAINT": {"percentile": inp, "category": "FAST"},
        "CUMULATIVE_LAYOUT_SHIFT_SCORE": {"percentile": cls, "category": "FAST"},
    }
    data = {"lighthouseResult": {"categories": {"performance": {"score": 0.91}}, "audits": {"largest-contentful-paint": {"numericValue": 1834.5}, "cumulative-layout-shift": {"numericValue": 0.012}, "total-blocking-time": {"numericValue": 40}}}}
    if origin_only:
        data["originLoadingExperience"] = {"metrics": metrics}
    else:
        data["loadingExperience"] = {"metrics": metrics, **({"origin_fallback": True} if fallback else {})}
    return data


class PageSpeedTests(unittest.TestCase):
    def test_good_field_data_passes_with_thresholds_in_evidence(self) -> None:
        checks, summary = od_psi.psi_checks(payload(), URL)
        self.assertEqual({row["id"]: row["status"] for row in checks}, {"cwv.lcp": "pass", "cwv.inp": "pass", "cwv.cls": "pass"})
        self.assertEqual(checks[0]["evidence"]["good_at_or_below"], 2500)
        self.assertEqual(summary["field_scope"], "url")
        self.assertEqual(summary["lab"], {"lcp_ms": 1834.5, "cls": 0.012, "tbt_ms": 40})
        self.assertEqual(summary["lab_performance_score"], 0.91)

    def test_slow_metrics_fail_by_threshold_band(self) -> None:
        rows = _support.by_id(od_psi.psi_checks(payload(lcp=4500, inp=300, cls=11), URL)[0])
        self.assertEqual((rows["cwv.lcp"]["status"], rows["cwv.lcp"]["priority"]), ("fail", "P1"))
        self.assertEqual((rows["cwv.inp"]["status"], rows["cwv.inp"]["priority"]), ("fail", "P2"))
        self.assertIn("0.11", rows["cwv.cls"]["title"])

    def test_no_field_data_stays_unknown_even_with_lab_numbers(self) -> None:
        data = payload()
        del data["loadingExperience"]
        checks, summary = od_psi.psi_checks(data, URL)
        self.assertEqual({row["status"] for row in checks}, {"unknown"})
        self.assertIsNone(summary["field_scope"])
        self.assertEqual(summary["field"], {})
        self.assertTrue(summary["lab"], "lab numbers are reported but never become a check")

    def test_origin_scope_is_labeled(self) -> None:
        self.assertEqual(od_psi.psi_checks(payload(fallback=True), URL)[1]["field_scope"], "origin")
        self.assertEqual(od_psi.psi_checks(payload(origin_only=True), URL)[1]["field_scope"], "origin")

    def test_request_url_and_key_never_reaches_an_error(self) -> None:
        url = od_psi.request_url("https://new.example/a?b=c d", "desktop", "SECRET123")
        self.assertIn("url=https%3A%2F%2Fnew.example%2Fa%3Fb%3Dc+d", url)
        self.assertIn("strategy=desktop", url)
        with self.assertRaises(AuditError):
            od_psi.request_url(URL, "tablet")

        def boom(request, **_kwargs):
            raise AuditError(f"fetch failed for {request}: timed out")

        with mock.patch.object(od_psi, "fetch_remote", side_effect=boom):
            with self.assertRaises(AuditError) as caught:
                od_psi.fetch_psi(URL, key="SECRET123")
        self.assertNotIn("SECRET123", str(caught.exception))
        self.assertIn("<key>", str(caught.exception))

    def test_quota_error_is_explained(self) -> None:
        body = b'{"error": {"code": 429, "message": "Quota exceeded"}}'
        with mock.patch.object(od_psi, "fetch_remote", return_value=("u", 429, {}, body, [])):
            with self.assertRaises(AuditError) as caught:
                od_psi.fetch_psi(URL)
        self.assertIn("Quota exceeded", str(caught.exception))
        self.assertIn("PAGESPEED_API_KEY", str(caught.exception))
        with mock.patch.object(od_psi, "fetch_remote", return_value=("u", 200, {}, b"<html>", [])):
            with self.assertRaises(AuditError):
                od_psi.fetch_psi(URL)

    def test_unexpected_error_bodies_are_clean_errors(self) -> None:
        for body in (b'{"error": "bad"}', b"[]", b'"text"'):
            with mock.patch.object(od_psi, "fetch_remote", return_value=("u", 400, {}, body, [])):
                with self.subTest(body=body), self.assertRaises(AuditError):
                    od_psi.fetch_psi(URL)


if __name__ == "__main__":
    unittest.main()
