"""Твой профиль Steam: библиотека и публичный вишлист."""

import logging

import requests

log = logging.getLogger("steambot")

RESOLVE_URL = "https://api.steampowered.com/ISteamUser/ResolveVanityURL/v1"
OWNED_URL = "https://api.steampowered.com/IPlayerService/GetOwnedGames/v1"
WISHLIST_URL = "https://store.steampowered.com/wishlist/id/{slug}/wishlist/loadmore/"
WISHLIST_API = "https://api.steampowered.com/IWishlistService/GetWishlist/v1"


def wishlist_ids(steamid: int, key: str, session: requests.Session) -> set:
    """Вишлист через официальный API. Пустой ответ — вишлист закрыт."""
    try:
        response = session.get(WISHLIST_API, params={"key": key, "steamid": steamid},
                              timeout=30)
        data = response.json().get("response", {})
    except (requests.RequestException, ValueError):
        return set()
    return {int(appid) for appid in data.get("appids", [])}


def steam_id(vanity: str, key: str, session: requests.Session) -> int | None:
    """Ник профиля (steamcommunity.com/id/<ник>) -> 64-битный steamid."""
    try:
        response = session.get(RESOLVE_URL, params={"key": key, "vanityurl": vanity,
                                                    "returncomments": 1}, timeout=30)
        data = response.json().get("response", {})
    except (requests.RequestException, ValueError):
        return None
    if data.get("success") == 1:
        return int(data["steamid"])
    log.info("ник Steam %s не найден: %s", vanity, data.get("message"))
    return None


def owned_games(steamid: int, key: str, session: requests.Session) -> set:
    """appid всех игр в библиотеке."""
    try:
        response = session.get(OWNED_URL, params={"key": key, "steamid": steamid,
                                                  "include_appinfo": 0,
                                                  "include_played_free_games": 1}, timeout=60)
        data = response.json().get("response", {})
    except (requests.RequestException, ValueError):
        return set()
    return {int(item["appid"]) for item in data.get("games", [])}


def wishlist_page(slug: str, session: requests.Session, page: int = 1) -> tuple:
    """JSON публичного вишлиста: (appid, имя) и признак, что страниц больше."""
    try:
        response = session.get(WISHLIST_URL.format(slug=slug),
                               params={"page": page, "count": 150, "columns": "recommendations",
                                       "numpaging": 1, "type": 0},
                               timeout=60, headers={"Referer": "https://store.steampowered.com/"})
        payload = response.json()
    except (requests.RequestException, ValueError):
        return [], False
    items = [(int(row["appid"]), row.get("title")) for row in payload.get("items", [])
             if str(row.get("type")) == "app"]
    return items, bool(payload.get("has_more"))


def full_wishlist(slug: str, session: requests.Session, max_pages: int = 20) -> list:
    items = []
    for page in range(1, max_pages + 1):
        batch, has_more = wishlist_page(slug, session, page)
        items.extend(batch)
        if not batch or not has_more:
            break
    return items
