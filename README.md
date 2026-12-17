# luna-free-games-feed

Public JSON feed of the claimable free games on Amazon Luna's Prime claims
page (<https://luna.amazon.com/claims/home>).

Amazon serves only a bot-protection shell to plain HTTP clients, so a GitHub
Action renders the page in headless Chromium every 6 hours (and on manual
dispatch) and commits `games.json` here. Home Assistant polls the file through
GitHub Pages, which serves it as `application/json`:

<https://cpatelclt.github.io/luna-free-games-feed/games.json>

(Not the `raw.githubusercontent.com` URL: that host serves `text/plain`, which
Home Assistant hands to templates unparsed and which silently breaks
`json_attributes` on REST sensors.)

Shape:

```json
{
  "updated": "2026-12-17T23:00:00+00:00",
  "games": [{
    "title": "Bloodshed",
    "url": "https://luna.amazon.com/claims/...",
    "platform": "epic",
    "first_seen": "2026-12-17T23:02:31+00:00"
  }]
}
```

## Cumulative history

`history.json` maps every title ever seen on the claims page to its original
`first_seen` timestamp, and is committed alongside the feed on every scrape.
Titles that rotate off the page keep their `first_seen` forever, so a game
that returns later is never mistaken for a new one.

The Home Assistant side stores only a small watermark (the newest `first_seen`
already notified) in an `input_text` helper and pushes a notification for
games whose `first_seen` is newer than the watermark — the unbounded history
lives here in the repo, not in Home Assistant's 255-char helper.

If a scrape finds nothing (bot wall / layout change) the script exits non-zero
and the last good feed stays in place.