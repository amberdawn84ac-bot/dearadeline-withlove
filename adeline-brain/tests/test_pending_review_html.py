"""Adversarial synthetic queue values must not become executable HTML."""
import unittest
from html.parser import HTMLParser

from app.curriculum.pending_review_html import REVIEW_PAGE_HEADERS, render_pending_review


class Collector(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tags, self.attributes, self.text = [], [], []

    def handle_starttag(self, tag, attrs):
        self.tags.append(tag)
        self.attributes.extend(attrs)

    def handle_data(self, data):
        self.text.append(data)


class ReviewMarkupTests(unittest.TestCase):
    def test_all_model_controlled_values_are_text(self):
        payload = '<img src=x onerror="window.bad=1"><script>bad()</script>'
        page = render_pending_review([dict(topic=payload, track=payload,
            needs_review_reason=payload, updated_at=payload, slug=payload,
            digest=payload)])
        parsed = Collector()
        parsed.feed(page)
        self.assertNotIn("script", parsed.tags)
        self.assertNotIn("img", parsed.tags)
        self.assertNotIn("button", parsed.tags)
        self.assertNotIn("form", parsed.tags)
        self.assertFalse(any(k.startswith("on") for k, _ in parsed.attributes))
        self.assertIn(payload, "".join(parsed.text))
        self.assertNotIn("localStorage", page)
        self.assertNotIn("document.cookie", page)
        self.assertIn("Not verified", page)

    def test_only_wellformed_digest_shown(self):
        digest = "a" * 64
        page = render_pending_review([{"topic":"Lesson", "digest":digest}])
        self.assertIn(digest, page)
        self.assertIn("read-only", page)

    def test_empty_and_missing(self):
        self.assertIn("No pending lessons", render_pending_review([]))
        self.assertIn("Not verified", render_pending_review([{}]))

    def test_defense_in_depth_headers(self):
        headers = REVIEW_PAGE_HEADERS
        self.assertEqual(headers["Cache-Control"], "private, no-store")
        for rule in ("default-src 'none'", "form-action 'none'", "frame-ancestors 'none'"):
            self.assertIn(rule, headers["Content-Security-Policy"])
        self.assertNotIn("script-src 'unsafe-inline'", headers["Content-Security-Policy"])


if __name__ == "__main__":
    unittest.main()
