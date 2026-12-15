from __future__ import annotations

import unittest

import _support
from od_headers import NAMES, header_checks

GOOD = {
    "Strict-Transport-Security": "max-age=63072000; includeSubDomains; preload",
    "X-Content-Type-Options": "nosniff",
    "Content-Security-Policy": "default-src 'self'; frame-ancestors 'none'",
    "Referrer-Policy": "strict-origin-when-cross-origin",
}


class HeaderTests(unittest.TestCase):
    def test_full_header_set_passes(self) -> None:
        checks = header_checks("https://new.example/", GOOD)
        self.assertEqual([row["id"] for row in checks], list(NAMES))
        self.assertEqual({row["status"] for row in checks}, {"pass"})

    def test_missing_and_weak_headers_fail_with_priorities(self) -> None:
        rows = _support.by_id(header_checks("https://new.example/", {"strict-transport-security": "max-age=300", "referrer-policy": "unsafe-url", "x-frame-options": "DENY"}))
        self.assertEqual((rows["headers.hsts"]["status"], rows["headers.hsts"]["priority"]), ("fail", "P3"))
        self.assertEqual(rows["headers.nosniff"]["status"], "fail")
        self.assertEqual(rows["headers.frame_protection"]["status"], "pass")
        self.assertEqual(rows["headers.csp"]["status"], "fail")
        self.assertEqual(rows["headers.referrer_policy"]["status"], "fail")
        rows = _support.by_id(header_checks("https://new.example/", {}))
        self.assertEqual((rows["headers.hsts"]["status"], rows["headers.hsts"]["priority"]), ("fail", "P2"))

    def test_plain_http_fails_transport_and_skips_hsts(self) -> None:
        rows = _support.by_id(header_checks("http://new.example/", GOOD))
        self.assertEqual((rows["transport.https"]["status"], rows["transport.https"]["priority"]), ("fail", "P1"))
        self.assertEqual(rows["headers.hsts"]["status"], "unknown")

    def test_local_file_is_unknown_not_failed(self) -> None:
        self.assertEqual({row["status"] for row in header_checks("https://new.example/", None)}, {"unknown"})


if __name__ == "__main__":
    unittest.main()
