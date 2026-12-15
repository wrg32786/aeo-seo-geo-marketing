from __future__ import annotations

import socket
import unittest
from unittest import mock

import _support  # noqa: F401
import od_fetch
from od_urlsafety import UnsafeURL, canonical_host, check_url_shape, is_public_ip


class UrlSafetyTests(unittest.TestCase):
    def test_non_public_addresses_are_refused(self) -> None:
        for value in ("127.0.0.1", "10.0.0.8", "169.254.169.254", "100.100.100.200", "192.168.1.1", "0.0.0.0", "::1", "::ffff:127.0.0.1", "::ffff:10.0.0.1", "64:ff9b::7f00:1", "2002:7f00:1::", "fd00:ec2::254", "fe80::1", "fe80::1%eth0", "not-an-ip"):
            with self.subTest(value=value):
                self.assertFalse(is_public_ip(value))

    def test_public_addresses_pass(self) -> None:
        for value in ("93.184.216.34", "8.8.8.8", "2606:4700:4700::1111", "::ffff:8.8.8.8"):
            with self.subTest(value=value):
                self.assertTrue(is_public_ip(value))

    def test_obfuscated_ipv4_is_normalized_then_refused(self) -> None:
        self.assertEqual(canonical_host("0x7f.0.0.1"), "127.0.0.1")
        self.assertEqual(canonical_host("2130706433"), "127.0.0.1")
        self.assertEqual(canonical_host("Example.COM."), "example.com")
        for url in ("http://2130706433/", "http://0x7f.0.0.1/", "http://127.1/", "http://0177.0.0.1/"):
            with self.subTest(url=url), self.assertRaises(UnsafeURL):
                check_url_shape(url)

    def test_confusable_url_shapes_are_refused(self) -> None:
        bad = (
            "http://localhost/", "http://metadata.google.internal/", "http://db.internal/", "http://printer.local/",
            "https://user:pass@example.com/", "https://example.com@evil.test/", "https://example.com\\@evil.test/",
            "https://exa%6dple.com/", " https://example.com/", "https://example.com/\n", "https://example.com/a b",
            "file:///etc/passwd", "ftp://example.com/", "gopher://example.com/", "https:///nohost", "https://example.com:99999/",
        )
        for url in bad:
            with self.subTest(url=url), self.assertRaises(UnsafeURL):
                check_url_shape(url)
        self.assertEqual(check_url_shape("https://Example.com/a?b=c").hostname, "example.com")

    def test_fetcher_uses_the_policy_and_pins_the_validated_address(self) -> None:
        with self.assertRaises(od_fetch.AuditError):
            od_fetch.validate_public_url("http://2130706433/")
        mapped = (socket.AF_INET6, socket.SOCK_STREAM, 6, "", ("::ffff:10.0.0.1", 443, 0, 0))
        with mock.patch.object(od_fetch.socket, "getaddrinfo", return_value=[mapped]):
            with self.assertRaises(od_fetch.AuditError):
                od_fetch.validate_public_url("https://rebind.example.org/")
        # A redirect to a private address is refused before any second request.
        hops = iter([(302, "Found", {"location": "http://169.254.169.254/latest/meta-data/"}, b"")])
        with mock.patch.object(od_fetch, "_request", side_effect=lambda *a, **k: next(hops)):
            with self.assertRaises(od_fetch.AuditError):
                od_fetch.fetch_remote("https://example.org/", timeout=1, max_bytes=1024, max_redirects=3, user_agent="t")

    def test_request_line_is_ascii_for_accented_paths_and_idn_hosts(self) -> None:
        sent: list[bytes] = []

        class Sock:
            def settimeout(self, _value): pass
            def connect(self, _address): pass
            def sendall(self, data): sent.append(data); raise OSError("stop after the request line")
            def close(self): pass

        public = [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 80))]
        with mock.patch.object(od_fetch.socket, "getaddrinfo", return_value=public), mock.patch.object(od_fetch.socket, "socket", return_value=Sock()):
            for url in ("http://example.org/caf\u00e9/na\u00efve?q=\u00fc&ok=%20", "http://b\u00fccher.example/"):
                with self.assertRaises(od_fetch.AuditError):
                    od_fetch._request(url, timeout=1, max_bytes=1024, user_agent="t")
        self.assertTrue(sent[0].startswith(b"GET /caf%C3%A9/na%C3%AFve?q=%C3%BC&ok=%20 HTTP/1.1\r\nHost: example.org\r\n"))
        self.assertIn(b"Host: xn--bcher-kva.example\r\n", sent[1])

    def test_malformed_redirect_and_windows_paths_are_clean_errors(self) -> None:
        hops = iter([(301, "Moved", {"location": "http://[bad/"}, b"")])
        public = [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 443))]
        with mock.patch.object(od_fetch, "_request", side_effect=lambda *a, **k: next(hops)), mock.patch.object(od_fetch.socket, "getaddrinfo", return_value=public):
            with self.assertRaises(od_fetch.AuditError):
                od_fetch.fetch_remote("https://example.org/", timeout=1, max_bytes=1024, max_redirects=3, user_agent="t")
        with self.assertRaises(od_fetch.AuditError) as caught:
            od_fetch.load_target("C:\\site\\missing-page.html")
        self.assertIn("not a file", str(caught.exception), "a Windows drive path is a file path, not a URL scheme")


class MalformedHostTests(unittest.TestCase):
    """A host label a server can put in a redirect or a sitemap must not raise a traceback."""

    def test_empty_or_long_label_is_an_audit_error(self) -> None:
        from od_fetch import AuditError, resolve_public_host, validate_public_url

        for host in ("a..b", "a" * 64 + ".example"):
            with self.assertRaises(AuditError):
                resolve_public_host(host, 80)
            with self.assertRaises(AuditError):
                validate_public_url(f"http://{host}/s.xml")

    def test_unparseable_link_is_not_a_url(self) -> None:
        from od_site_cli import _is_url

        self.assertFalse(_is_url("http://[bad/"))
        self.assertTrue(_is_url("https://site.test/"))


if __name__ == "__main__":
    unittest.main()
