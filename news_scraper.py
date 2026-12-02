"""News Headlines Web Scraper — Day 12.

Fetch the front page of a news aggregator and list its headlines.

Default source is Hacker News (https://news.ycombinator.com), chosen
because it is a plain-HTML front page with no login, no API key and no
paywall. The parser is written with the standard library only
(urllib + html.parser), so there is nothing to install.

Ethics / robots.txt:
    Before fetching a page, the scraper reads the site's robots.txt and
    refuses to fetch a path that is disallowed for all crawlers
    (``User-agent: *``). It also sends a descriptive User-Agent, fetches
    each page once, and never follows links or submits forms. Scraping
    is for personal learning — always check a site's terms before
    reusing its content, and prefer an official API/RSS feed when one
    exists.

Usage:
    python news_scraper.py                      # top 10 HN headlines
    python news_scraper.py --limit 5
    python news_scraper.py --output headlines.json
    python news_scraper.py --url https://news.ycombinator.com/newest
"""

import argparse
import csv
import json
import sys
import urllib.error
import urllib.parse
import urllib.request
from html.parser import HTMLParser

DEFAULT_URL = "https://news.ycombinator.com/"
USER_AGENT = "MiniProjects-NewsScraper/1.0 (learning project; +https://github.com/imran-shar)"
TIMEOUT = 15


class HeadlineParser(HTMLParser):
    """Parse Hacker News front-page HTML into headline dicts.

    Each story on HN looks like::

        <tr class="athing">
          <td class="title"><span class="titleline">
            <a href="https://example.com/story">Story title</a>
          </span></td>
        </tr>
        <tr><td class="subtext"><span class="score">123 points</span> ...

    The score lives in the row *after* the title row, so the parser
    keeps the most recent headline open until its score (or the next
    title row) arrives.
    """

    def __init__(self, base_url):
        super().__init__()
        self.base_url = base_url
        self.headlines = []
        self._in_titleline = False
        self._in_link = False
        self._in_score = False
        self._current = None
        self._title_link_done = False

    def _flush(self):
        if self._current and self._current.get("title"):
            self.headlines.append(self._current)
        self._current = None
        self._title_link_done = False

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        cls = attrs.get("class", "")
        if tag == "span" and "titleline" in cls.split():
            self._flush()
            self._in_titleline = True
        elif tag == "a" and self._in_titleline and not self._title_link_done:
            # Only the FIRST link in a titleline is the story; HN adds a
            # second "site" link (e.g. from?site=github.com) which must
            # not overwrite the story title or URL.
            self._in_link = True
            self._title_link_done = True
            href = attrs.get("href", "")
            self._current = {
                "title": "",
                "url": urllib.parse.urljoin(self.base_url, href),
                "points": None,
            }
        elif tag == "span" and "score" in cls.split():
            self._in_score = True

    def handle_endtag(self, tag):
        if tag == "span" and self._in_titleline:
            self._in_titleline = False
        elif tag == "a" and self._in_link:
            self._in_link = False
        elif tag == "span" and self._in_score:
            self._in_score = False

    def handle_data(self, data):
        if self._in_link and self._current is not None:
            self._current["title"] += data
        elif self._in_score and self._current is not None:
            # "123 points" -> 123 ; "1 point" -> 1
            digits = "".join(ch for ch in data if ch.isdigit())
            if digits:
                self._current["points"] = int(digits)


def parse_headlines(html, base_url=DEFAULT_URL, limit=10):
    """Return up to ``limit`` headlines parsed from HN-style HTML.

    Duplicates (same URL twice) are dropped, keeping the first copy.
    Titles are stripped; entries with an empty title are skipped.
    """
    if limit < 1:
        raise ValueError("limit must be at least 1")
    parser = HeadlineParser(base_url)
    parser.feed(html)
    parser._flush()

    seen = set()
    results = []
    for item in parser.headlines:
        title = item["title"].strip()
        url = item["url"].strip()
        if not title or not url or url in seen:
            continue
        seen.add(url)
        results.append(
            {"rank": len(results) + 1, "title": title, "url": url,
             "points": item["points"]}
        )
        if len(results) >= limit:
            break
    return results


def fetch_html(url, timeout=TIMEOUT):
    """Download a page and return its text. Raises on HTTP/network error."""
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        charset = response.headers.get_content_charset() or "utf-8"
        return response.read().decode(charset, errors="replace")


def robots_allows(url):
    """True unless the site's robots.txt disallows this path for '*'.

    A missing/unreachable robots.txt is treated as allowed (the
    conservative choice is to still fetch politely, once, with a
    descriptive User-Agent). Only an explicit ``Disallow`` matching
    the path blocks the fetch.
    """
    parsed = urllib.parse.urlparse(url)
    robots_url = f"{parsed.scheme}://{parsed.netloc}/robots.txt"
    try:
        text = fetch_html(robots_url)
    except Exception:
        return True
    path = parsed.path or "/"
    in_wildcard = False
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if ":" not in line:
            continue
        field, value = (part.strip() for part in line.split(":", 1))
        field = field.lower()
        if field == "user-agent":
            in_wildcard = value == "*"
        elif field == "disallow" and in_wildcard:
            rule = value or "/"
            if rule == "/" or path.startswith(rule):
                return False
    return True


def save_json(headlines, path):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(headlines, f, indent=2, ensure_ascii=False)


def save_csv(headlines, path):
    with open(path, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=["rank", "title", "url", "points"])
        writer.writeheader()
        writer.writerows(headlines)


def get_headlines(url=DEFAULT_URL, limit=10, check_robots=True):
    """Fetch a page and return its headlines (robots-checked by default)."""
    if check_robots and not robots_allows(url):
        raise ValueError(f"robots.txt disallows fetching {url}")
    return parse_headlines(fetch_html(url), base_url=url, limit=limit)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Scrape news headlines from a front page.")
    parser.add_argument("--url", default=DEFAULT_URL, help="page to scrape (default: Hacker News)")
    parser.add_argument("--limit", type=int, default=10, help="max headlines (default: 10)")
    parser.add_argument("--output", help="save results as JSON (.json) or CSV (.csv)")
    parser.add_argument("--no-robots-check", action="store_true",
                        help="skip the robots.txt check (not recommended)")
    args = parser.parse_args(argv)

    if args.limit < 1:
        print("error: --limit must be at least 1", file=sys.stderr)
        return 2
    try:
        headlines = get_headlines(args.url, args.limit,
                                  check_robots=not args.no_robots_check)
    except (urllib.error.URLError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    if not headlines:
        print("No headlines found on that page.")
        return 0
    for item in headlines:
        points = f" ({item['points']} points)" if item["points"] is not None else ""
        print(f"{item['rank']:>2}. {item['title']}{points}\n    {item['url']}")
    if args.output:
        if args.output.endswith(".csv"):
            save_csv(headlines, args.output)
        else:
            save_json(headlines, args.output)
        print(f"\nSaved {len(headlines)} headlines to {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
