"""Tests for the Day 12 News Headlines Web Scraper.

All parsing tests use fixed sample HTML — no network needed.
Network calls are mocked; the one live check lives in the demo, not here.
"""

import csv
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from news_scraper import (  # noqa: E402
    get_headlines,
    parse_headlines,
    robots_allows,
    save_csv,
    save_json,
)

SAMPLE_HTML = """
<html><body><table>
<tr class="athing"><td class="title"><span class="titleline">
<a href="https://example.com/first">First story</a></span></td></tr>
<tr><td class="subtext"><span class="score">123 points</span></td></tr>
<tr class="athing"><td class="title"><span class="titleline">
<a href="item?id=456">Second story (relative link)</a></span></td></tr>
<tr><td class="subtext"><span class="score">1 point</span></td></tr>
<tr class="athing"><td class="title"><span class="titleline">
<a href="https://example.com/third">Third story, no score yet</a></span></td></tr>
<tr><td class="subtext"></td></tr>
</table></body></html>
"""

ROBOTS_ALLOW = "User-agent: *\nDisallow: /private/\n"
ROBOTS_BLOCK = "User-agent: *\nDisallow: /\n"
ROBOTS_OTHER_AGENT = "User-agent: Googlebot\nDisallow: /\n"


class TestParseHeadlines(unittest.TestCase):
    def test_three_headlines_with_titles_urls_points(self):
        out = parse_headlines(SAMPLE_HTML, base_url="https://news.ycombinator.com/")
        self.assertEqual(len(out), 3)
        self.assertEqual(out[0]["title"], "First story")
        self.assertEqual(out[0]["url"], "https://example.com/first")
        self.assertEqual(out[0]["points"], 123)
        self.assertEqual(out[0]["rank"], 1)

    def test_relative_url_resolved_against_base(self):
        out = parse_headlines(SAMPLE_HTML, base_url="https://news.ycombinator.com/")
        self.assertEqual(out[1]["url"], "https://news.ycombinator.com/item?id=456")
        self.assertEqual(out[1]["points"], 1)

    def test_missing_score_is_none_not_zero(self):
        out = parse_headlines(SAMPLE_HTML, base_url="https://news.ycombinator.com/")
        self.assertIsNone(out[2]["points"])

    def test_limit_is_respected(self):
        out = parse_headlines(SAMPLE_HTML, limit=2)
        self.assertEqual(len(out), 2)
        self.assertEqual([h["rank"] for h in out], [1, 2])

    def test_limit_below_one_rejected(self):
        with self.assertRaises(ValueError):
            parse_headlines(SAMPLE_HTML, limit=0)

    def test_empty_html_gives_empty_list(self):
        self.assertEqual(parse_headlines("<html></html>"), [])

    def test_duplicate_urls_deduplicated(self):
        html = SAMPLE_HTML + SAMPLE_HTML  # same 3 stories twice
        out = parse_headlines(html)
        self.assertEqual(len(out), 3)

    def test_empty_title_skipped(self):
        html = ('<span class="titleline"><a href="https://x.example/">'
                "   </a></span>")
        self.assertEqual(parse_headlines(html), [])

    def test_second_site_link_in_titleline_is_ignored(self):
        # Hacker News puts a "from?site=..." link after the story link
        # inside the same titleline span; the story title must win.
        html = ('<span class="titleline">'
                '<a href="https://example.com/story">Real story title</a> '
                '<span class="sitebit comhead">(<a href="from?site=example.com">'
                "example.com</a>)</span></span>")
        out = parse_headlines(html, base_url="https://news.ycombinator.com/")
        self.assertEqual(len(out), 1)
        self.assertEqual(out[0]["title"], "Real story title")
        self.assertEqual(out[0]["url"], "https://example.com/story")


class TestRobots(unittest.TestCase):
    def _mock_fetch(self, text):
        return mock.patch("news_scraper.fetch_html", return_value=text)

    def test_allowed_when_path_not_disallowed(self):
        with self._mock_fetch(ROBOTS_ALLOW):
            self.assertTrue(robots_allows("https://news.ycombinator.com/"))

    def test_blocked_when_root_disallowed(self):
        with self._mock_fetch(ROBOTS_BLOCK):
            self.assertFalse(robots_allows("https://news.ycombinator.com/"))

    def test_rule_for_other_agent_does_not_apply(self):
        with self._mock_fetch(ROBOTS_OTHER_AGENT):
            self.assertTrue(robots_allows("https://news.ycombinator.com/"))

    def test_unreachable_robots_txt_is_allowed(self):
        with mock.patch("news_scraper.fetch_html", side_effect=Exception("down")):
            self.assertTrue(robots_allows("https://news.ycombinator.com/"))


class TestFetchAndSave(unittest.TestCase):
    def test_get_headlines_uses_fetched_html(self):
        with mock.patch("news_scraper.fetch_html", return_value=SAMPLE_HTML), \
                mock.patch("news_scraper.robots_allows", return_value=True):
            out = get_headlines("https://news.ycombinator.com/", limit=1)
        self.assertEqual(len(out), 1)
        self.assertEqual(out[0]["title"], "First story")

    def test_get_headlines_refuses_when_robots_disallows(self):
        with mock.patch("news_scraper.robots_allows", return_value=False):
            with self.assertRaises(ValueError):
                get_headlines("https://news.ycombinator.com/")

    def test_save_json_roundtrip(self):
        data = parse_headlines(SAMPLE_HTML, limit=2)
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "headlines.json")
            save_json(data, path)
            with open(path, encoding="utf-8") as f:
                self.assertEqual(json.load(f), data)

    def test_save_csv_roundtrip(self):
        data = parse_headlines(SAMPLE_HTML, limit=2)
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "headlines.csv")
            save_csv(data, path)
            with open(path, encoding="utf-8", newline="") as f:
                rows = list(csv.DictReader(f))
            self.assertEqual(len(rows), 2)
            self.assertEqual(rows[0]["title"], "First story")
            self.assertEqual(rows[0]["points"], "123")


if __name__ == "__main__":
    unittest.main()
