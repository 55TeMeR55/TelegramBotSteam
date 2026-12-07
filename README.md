# Steam legacy games bot (Telegram)

The bot crawls the whole Steam catalog and messages Telegram chats about:
remasters and remakes from all time, legacy games (released up to a chosen year,
once each), delisting of games from a user's wishlist, and the original release
year from Wikipedia. It runs on GitHub Actions — no server needed.

Every person who writes to the bot gets their own profile: their own lists,
own filters, own message counters. All messages are in English.

## Commands (send to the bot)

| command | meaning |
|---|---|
| `/start`, `/help` | command list |
| `/wishlist <link>` | your public Steam wishlist, e.g. `store.steampowered.com/wishlist/id/name` |
| `/stopgame <name>` | your stopgame.ru wishlist owner name |
| `/library <profile link>` | marks games you own (needs `STEAM_API_KEY` secret) |
| `/years 2013` | games released up to this year count as legacy |
| `/keywords remaster, remake` | words that mark a remaster |
| `/price 15` | max price in $, `0` = any |
| `/free off` | skip free-to-play games |
| `/dlc on` | include DLC |
| `/news on` | delisting news for your lists |
| `/remove off` | switch off "removed from sale" alerts |
| `/status` | what the bot knows about you |
| `/stop` | unsubscribe |

Message format: name, kind (legacy / remaster), badges (💜 Steam wishlist,
✔ in library, 🔶 stopgame wishlist), Steam release year, original release year,
tags, genres, price, developer, publisher, the Steam description, link.

## How the catalog is crawled

Steam no longer publishes the full app list (`ISteamApps/GetAppList` is closed,
`IStoreService/GetAppList` needs a developer key), so the bot reads store search
pages. Each page (25 cards) carries appid, name, release date, price, discount,
tags and the image. Pagination is stored in `state/state.json`.

Two orders are crawled in turns, positions persist between cycles:
1. `Name_ASC` — alphabetical, the whole catalog. Only this reaches games released
   before 2014; the release-date listing stops around 2015.
2. `Released_DESC` — newest releases, where remasters and remakes live.

Steam blocks the crawler after ~30 pages, so the crawl runs in bursts of 30
pages with a pause, `burst_pages` and `burst_pause` in `config.json`.

Rules: a title containing a remaster keyword, or a card tagged
Remake (5708) / Classic (1693) / Nostalgia (14720) → remaster message; release
year ≤ `old_max_year` → legacy message, once. A candidate is then checked against
the real store page (type `game`, genres, price, blacklist), so DLC, guides and
software are not sent. Sent games are remembered per user and never repeated.

## Lists and delisting watch

For each user the bot keeps: Steam wishlist (from a public wishlist link, read
page by page; a CSV export sent as a file in chat also works), stopgame wishlist
(names resolved to appids through store search), and the Steam library. It
reports:
* 🚫 the Steam page of a wishlisted game is gone;
* 🚫 the price disappeared while the game is not free;
* 📉 store news whose title mentions removal (removed, no longer, delist, …).

## Running

```powershell
python -m venv .venv
.\.venv\Scripts\activate
pip install -r requirements.txt
Copy-Item .env.example .env      # fill in the token
python main.py --probe 4200960   # filters on one game
python main.py --once --dry-run  # cycle without sending
python main.py --once            # cycle with sending
```

## GitHub Actions

1. Push this code to a repository.
2. Secrets: `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID` (the owner's chat, auto-
   subscribed), optional `STEAM_API_KEY` for library detection.
3. `.github/workflows/steam-bot.yml` runs `python main.py --once` every 10 minutes
   and commits the state back (`contents: write` permission is set).

Scheduled runs for private repositories on the free plan run about once a day;
make the repository public for the 10-minute schedule. "Run workflow" starts a
cycle outside the schedule.

## Configuration (`config.json`)

Global defaults; each user can override them with commands.
`old_max_year`, `remake_tag_ids`, `remaster_keywords`, `blacklist_keywords`,
`interest_genres`, `exclude_genres`, `include_free`, `include_dlc`,
`max_price_usd`, `crawl_sources`, `crawl_pages_per_run`, `burst_pages`,
`burst_pause`, `verify_per_run`, `max_messages_per_run`, `watch_check_per_run`,
`seed_news_per_run`, `resolve_per_run`, `sg_pages_per_run`, `wiki_per_run`,
`removal_keywords`, `request_sleep`.

Per-user settings live in `state/state.json` under `users`: lists (gzip + base64
appid lists), settings, news ids, last prices, message counters.

## Environment

`TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`, `STEAM_API_KEY` (optional),
`STEAM_LANG` (english/russian), `STEAM_CC` (US/ru — price currency).
