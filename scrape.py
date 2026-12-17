"""Scrape claimable free games from Amazon Luna's claims page.

Renders https://luna.amazon.com/claims/home in headless Chromium (plain HTTP
gets an Amazon bot-protection shell), extracts every claimable item link
(/claims/<slug>/dp/amzn1.pg.item.<id>), and writes games.json:

    {"updated": "<iso8601>", "games": [{"title": ..., "url": ..., "platform": ...,
                                        "first_seen": "<iso8601>"}]}

`first_seen` is the UTC time this title first appeared on the claims page,
tracked cumulatively in history.json (title -> first_seen). Titles that
rotate off the page keep their original first_seen forever, so downstream
consumers (the Home Assistant notify automation) can tell genuinely new
games from ones that merely rotated back in, without storing an unbounded
history themselves.

Exits non-zero when nothing is found so the last good feed stays in place.
"""

import json
import os
import re
import sys
from datetime import datetime, timezone

from playwright.sync_api import sync_playwright

URL = "https://luna.amazon.com/claims/home"
HISTORY_FILE = "history.json"
UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)
ITEM_RE = re.compile(r"/dp/amzn1\.pg\.item\.[0-9a-fA-F-]+/?$")
KNOWN_PLATFORMS = {"epic", "gog", "aga", "amazon", "luna", "steam", "uplay", "egs"}


def main() -> int:
    anchors = []
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(user_agent=UA)
        page.goto(URL, wait_until="domcontentloaded", timeout=60_000)
        try:
            page.wait_for_selector('a[href*="/claims/"]', timeout=30_000)
        except Exception:
            pass  # fall through; empty result below fails the run
        # nudge lazy-loaded sections
        page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
        page.wait_for_timeout(4000)
        anchors = page.evaluate(
            "() => Array.from(document.querySelectorAll('a')).map(a => ({href: a.href, text: (a.textContent || '').trim()}))"
        )
        browser.close()

    games = {}
    for a in anchors:
        href = a["href"].split("?")[0].split("#")[0]
        m = re.search(r"/claims/([^/]+)/dp/amzn1\.pg\.item\.", href)
        if not m:
            continue
        slug = m.group(1)
        # Each claim card is a single anchor whose text also contains the
        # nested button label ("BloodshedClaim game"); strip it.
        text = re.sub(r"\s*Claim game\s*$", "", " ".join(a["text"].split())).strip()
        if not text or text.lower().startswith("claim"):
            continue  # skip pure button anchors
        parts = slug.rsplit("-", 1)
        platform = parts[-1] if len(parts) == 2 and parts[-1] in KNOWN_PLATFORMS else ""
        games.setdefault(href, {"title": text, "url": href, "platform": platform})

    now = datetime.now(timezone.utc).isoformat(timespec="seconds")

    # Cumulative history: title -> first_seen. Titles that rotate off the
    # claims page keep their original first_seen forever so consumers can
    # distinguish genuinely new games from rotated-back ones.
    history = {}
    if os.path.exists(HISTORY_FILE):
        try:
            with open(HISTORY_FILE, encoding="utf-8") as fh:
                history = json.load(fh)
        except (json.JSONDecodeError, OSError) as exc:
            print(f"warning: unreadable {HISTORY_FILE} ({exc}); starting fresh", file=sys.stderr)
            history = {}

    # `games` is keyed by claim URL, so iterate .values() for titles.
    new_titles = [g["title"] for g in games.values() if g["title"] not in history]
    for g in games.values():
        history.setdefault(g["title"], now)
    for g in games.values():
        g["first_seen"] = history[g["title"]]

    feed = {
        "updated": now,
        "games": list(games.values()),
    }
    if not feed["games"]:
        print("no claimable games found - Amazon bot wall or layout change", file=sys.stderr)
        return 1
    with open("games.json", "w", encoding="utf-8") as fh:
        json.dump(feed, fh, indent=2, ensure_ascii=False)
        fh.write("\n")
    with open(HISTORY_FILE, "w", encoding="utf-8") as fh:
        json.dump(history, fh, indent=2, ensure_ascii=False, sort_keys=True)
        fh.write("\n")
    print(f"wrote {len(feed['games'])} games ({len(new_titles)} new: {new_titles or '-'})")
    for g in feed["games"]:
        print(f"  - {g['title']} [{g['platform']}] first_seen={g['first_seen']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())