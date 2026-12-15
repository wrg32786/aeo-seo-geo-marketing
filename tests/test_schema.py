from __future__ import annotations

import json
import unittest
from datetime import date

import _support
from od_schema import TEMPLATE_DIR, generate, render, schema_checks, template_names

URL = "https://new.example/"
TODAY = date(2026, 6, 1)


def page(*blocks: dict | list, body: str = "") -> str:
    scripts = "".join(f'<script type="application/ld+json">{json.dumps(block)}</script>' for block in blocks)
    return f"<html><head>{scripts}</head><body><h1>T</h1>{body}</body></html>"


def _flat(value, path=""):
    if isinstance(value, dict):
        for key, child in value.items():
            yield from _flat(child, f"{path}.{key}" if path else key)
    elif isinstance(value, list):
        for index, child in enumerate(value):
            yield from _flat(child, f"{path}.{index}")
    else:
        yield path, value


def run(*blocks, **kwargs) -> dict:
    return _support.by_id(schema_checks(page(*blocks, body=kwargs.pop("body", "")), URL, today=TODAY, **kwargs))


class SchemaValidationTests(unittest.TestCase):
    def test_clean_markup_passes(self) -> None:
        org = {"@context": "https://schema.org", "@type": "Organization", "@id": URL + "#org", "name": "N", "url": URL, "logo": URL + "l.png", "sameAs": ["https://x.com/n"]}
        rows = run(org, is_home=True)
        self.assertFalse([row for row in rows.values() if row["status"] != "pass"], rows)

    def test_home_page_without_entity_markup_fails(self) -> None:
        rows = run(is_home=True)
        self.assertEqual(list(rows), ["schema.home_entity"])
        self.assertEqual(rows["schema.home_entity"]["status"], "fail")
        self.assertEqual(run(), {}, "no markup on an inner page is not judged")

    def test_missing_properties_context_and_placeholders(self) -> None:
        rows = run({"@type": "Product", "name": "{Product name}", "offers": {"@type": "Offer", "price": "9"}}, {"@context": "https://schema.org", "@type": "WebSite", "name": "N", "url": "https://example.com/"})
        self.assertEqual(rows["schema.context"]["evidence"]["blocks"], ["Product"])
        self.assertEqual(rows["schema.required_properties"]["evidence"]["gaps"], [{"type": "Offer", "missing": ["priceCurrency"]}])
        self.assertEqual((rows["schema.placeholders"]["status"], rows["schema.placeholders"]["priority"]), ("fail", "P1"))
        self.assertEqual(len(rows["schema.placeholders"]["evidence"]["examples"]), 2)
        self.assertEqual(rows["schema.recommended_properties"]["status"], "review")

    def test_search_action_token_is_not_a_placeholder(self) -> None:
        site = {"@context": "https://schema.org", "@type": "WebSite", "name": "N", "url": URL, "potentialAction": {"@type": "SearchAction", "target": URL + "?q={search_term_string}"}}
        self.assertEqual(run(site)["schema.placeholders"]["status"], "pass")

    def test_dates(self) -> None:
        post = {"@context": "https://schema.org", "@type": "BlogPosting", "headline": "H", "datePublished": "2026-03-03", "dateModified": "2026-02-01"}
        self.assertIn("earlier than datePublished", run(post)["schema.dates"]["detail"])
        post.update(datePublished="March 3", dateModified="2027-01-01T00:00:00Z")
        problems = {row["problem"] for row in run(post)["schema.dates"]["evidence"]["dates"]}
        self.assertEqual(problems, {"not ISO 8601", "in the future"})
        post.update(datePublished="2026-03-03T09:00:00+00:00", dateModified="2026-03-04")
        self.assertEqual(run(post)["schema.dates"]["status"], "pass")

    def test_urls_on_another_host(self) -> None:
        org = {"@context": "https://schema.org", "@type": "Organization", "name": "N", "url": "https://old.example/", "sameAs": ["https://github.com/n"]}
        row = run(org, old_hosts=["old.example"])["schema.url_host"]
        self.assertEqual((row["status"], row["priority"], row["category"]), ("fail", "P0", "hosts"))
        self.assertEqual(run(org)["schema.url_host"]["priority"], "P1")
        org["url"] = "https://www.new.example/"
        self.assertEqual(run(org)["schema.url_host"]["status"], "pass", "sameAs profiles are not the entity URL")

    def test_faq_questions_must_be_visible(self) -> None:
        faq = {"@context": "https://schema.org", "@type": "FAQPage", "mainEntity": [
            {"@type": "Question", "name": "Is it free?", "acceptedAnswer": {"@type": "Answer", "text": "Yes."}},
            {"@type": "Question", "name": "Is it hidden?", "acceptedAnswer": {"@type": "Answer", "text": "Yes."}}]}
        rows = run(faq, body="<h2>Is it free?</h2><p>Yes.</p>")
        self.assertEqual(rows["schema.faq_visible"]["evidence"]["examples"], ["Is it hidden?"])
        self.assertEqual(rows["schema.no_rich_result"]["status"], "review")

    def test_braces_in_prose_partial_dates_and_nested_entities_are_not_false_failures(self) -> None:
        post = {"@context": "https://schema.org", "@type": "BlogPosting", "headline": "CSS basics: a {color: red} explained", "dateModified": "2024-05", "datePublished": "2024",
                "author": {"@type": "Person", "name": "A", "url": "https://www.linkedin.com/in/a"}, "publisher": {"@type": "Organization", "name": "Parent", "url": "https://parent.test/"}}
        rows = run(post)
        self.assertEqual(rows["schema.placeholders"]["status"], "pass")
        self.assertEqual(rows["schema.dates"]["status"], "pass")
        self.assertEqual(rows["schema.url_host"]["status"], "pass", "an author profile elsewhere is not a host problem")

    def test_breadcrumb_items_and_graph_entities_on_another_host_fail(self) -> None:
        crumbs = {"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [{"@type": "ListItem", "position": 1, "name": "Home", "item": "https://old.example/"}]}
        self.assertEqual(run(crumbs, old_hosts=["old.example"])["schema.url_host"]["priority"], "P0")
        graph = {"@context": "https://schema.org", "@graph": [{"@type": "WebSite", "name": "N", "url": "https://elsewhere.test/"}]}
        self.assertEqual(run(graph)["schema.url_host"]["status"], "fail")
        bad = {"@context": "https://schema.org", "@type": "Organization", "name": "N", "url": "http://[oops"}
        self.assertIn("schema.url_host", run(bad), "a malformed URL must not crash the check")


class SchemaGeneratorTests(unittest.TestCase):
    def test_every_template_is_valid_and_has_a_type(self) -> None:
        names = template_names()
        for required in ("article", "blogposting", "breadcrumblist", "person", "course", "product", "newsletter", "event", "localbusiness", "videoobject", "organization", "website"):
            self.assertIn(required, names)
        for name in names:
            with self.subTest(template=name):
                doc = json.loads((TEMPLATE_DIR / f"{name}.json").read_text(encoding="utf-8"))
                self.assertEqual(doc["@context"], "https://schema.org")
                self.assertTrue(doc["@type"])
                _doc, unfilled = generate(name, {})
                self.assertTrue(unfilled, "an untouched template must report its placeholders")

    def test_unfilled_fields_are_reported_then_dropped_never_invented(self) -> None:
        doc, unfilled = generate("product", {"name": "Widget", "offers.price": "49", "offers.priceCurrency": "USD"}, site="https://new.example")
        self.assertIn("sku", unfilled)
        self.assertNotIn("name", unfilled)
        doc, unfilled = generate("product", {"name": "Widget", "offers.price": "49", "offers.priceCurrency": "USD"}, site="https://new.example", drop_unfilled=True)
        self.assertEqual(unfilled, [])
        self.assertEqual(doc, {"@context": "https://schema.org", "@type": "Product", "name": "Widget", "offers": {"@type": "Offer", "price": "49", "priceCurrency": "USD"}})
        self.assertNotIn("aggregateRating", json.dumps(doc))

    def test_no_template_example_value_is_ever_emitted_as_a_fact(self) -> None:
        structural = {"@context", "@type", "position"}
        for name in template_names():
            for site in (None, "https://real.test"):
                with self.subTest(template=name, site=site):
                    doc, unfilled = generate(name, {"name": "Supplied"}, site=site, drop_unfilled=True)
                    self.assertEqual(unfilled, [])
                    for path, value in _flat(doc):
                        key = path.rsplit(".", 1)[-1]
                        allowed_site = site and "." not in path and value in {site + "/", site + "/#organization", site + "/#website", site + "/#business"}
                        self.assertTrue(key in structural or path == "name" or allowed_site, f"{name}: {path}={value!r} was not supplied")
        _doc, unfilled = generate("softwareapplication", {"name": "MyApp"})
        for literal in ("applicationCategory", "isAccessibleForFree", "offers.price", "offers.priceCurrency"):
            self.assertIn(literal, unfilled, "a template default must be confirmed with --set before it is written")
        self.assertNotIn("offers.@type", unfilled)

    def test_list_paths_site_swap_and_errors(self) -> None:
        doc, _unfilled = generate("breadcrumblist", {"itemListElement.0.name": "Home", "itemListElement.2.name": "Post"}, site="https://new.example/x")
        self.assertEqual(doc["itemListElement"][0], {"@type": "ListItem", "position": 1, "name": "Home", "item": "https://new.example/"})
        with self.assertRaises(ValueError):
            generate("nope", {})
        with self.assertRaises(ValueError):
            generate("person", {"worksFor.9.name": "x"})
        with self.assertRaises(ValueError):
            generate("person", {}, site="ftp://x")

    def test_generated_markup_passes_validation_and_script_escape(self) -> None:
        doc, unfilled = generate("person", {"name": "Sam </script> Rivera", "jobTitle": "Editor"}, site="https://new.example", drop_unfilled=True)
        self.assertEqual(unfilled, [])
        html_block = render(doc, html=True)
        self.assertEqual(html_block.count("</script>"), 1)
        rows = _support.by_id(schema_checks(f"<html><head>{html_block}</head><body></body></html>", "https://new.example/about/", today=TODAY))
        self.assertFalse([row for row in rows.values() if row["status"] == "fail"], rows)


if __name__ == "__main__":
    unittest.main()
