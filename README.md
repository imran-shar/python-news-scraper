# News Headlines Web Scraper — Day 12

Fetch a news front page and list its top headlines — with a
`robots.txt` check first, so the scraper only fetches pages the site
allows.

Default source is **Hacker News** (`news.ycombinator.com`): plain HTML,
no login, no API key, no paywall. Everything uses the Python standard
library only — nothing to install.

## Features

- Top headlines with title, link and points (when shown)
- `--limit N` to choose how many headlines (default 10)
- `--url` to scrape a different HN-style front page
- `--output headlines.json` / `.csv` to save the results
- Reads `robots.txt` before fetching and refuses a disallowed path
- Relative links (e.g. `item?id=...`) resolved to full URLs
- Duplicate headlines removed; network failures reported cleanly

## How to run

No dependencies — Python 3.8+ is enough:

```bash
python news_scraper.py
```

```
 1. Show HN: ... (214 points)
    https://example.com/story
 2. ...
```

**Useful options:**

```bash
python news_scraper.py --limit 5
python news_scraper.py --output headlines.json
python news_scraper.py --url https://news.ycombinator.com/newest --limit 5
```

## How it works

1. `robots_allows()` fetches the site's `robots.txt` and checks whether
   the path is disallowed for `User-agent: *`. A missing robots.txt is
   treated as allowed; an explicit `Disallow` blocks the fetch.
2. `fetch_html()` downloads the page once, with a descriptive
   User-Agent identifying this as a learning project.
3. `HeadlineParser` (an `html.parser.HTMLParser`) reads each
   `<span class="titleline">` link and the `<span class="score">`
   in the row after it.
4. `parse_headlines()` strips titles, resolves relative URLs, drops
   duplicates and empty titles, and applies the limit.

## What you learn

- Fetching pages with `urllib.request` (headers, timeouts, decoding)
- Parsing real HTML with `html.parser` instead of regex
- Respecting `robots.txt` — the polite, legal baseline for scraping
- Saving structured results as JSON and CSV

## Run the tests

```bash
python -m unittest discover -v
```

All tests use fixed sample HTML or mocked network calls — no live
requests needed to run the suite.
