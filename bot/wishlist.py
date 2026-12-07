"""Вишлисты: CSV-экспорт вишлиста Steam и вишлист пользователя stopgame.ru."""

import csv
import logging
import re

import requests

STOPGAME_WISHLIST = "https://stopgame.ru/user/{user}/games/wishlist"
GAME_LINK_RE = re.compile(r'href="/game/[a-z0-9_]+"[\s">]*title="([^"]+)"', re.S)

log = logging.getLogger("steambot.wishlist")


def load_csv(path) -> list:
    """Steam-экспорт вишлиста: [(appid, имя), ...]. Колонки: game,id,..."""
    out = []
    with open(path, newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        for row in reader:
            appid = (row.get("id") or row.get("appid") or "").strip()
            name = (row.get("game") or row.get("name") or "").strip()
            if appid.isdigit():
                out.append((int(appid), name))
    return out


def stopgame_page(user: str, page: int, session: requests.Session) -> tuple:
    """Страница вишлиста stopgame: имена игр и есть ли следующая страница."""
    url = STOPGAME_WISHLIST.format(user=user)
    if page > 1:
        url = f"{url}/p{page}"
    response = session.get(url, timeout=40)
    if response.status_code != 200:
        return [], False
    body = response.content.decode("utf-8", "replace")
    names = GAME_LINK_RE.findall(body)
    has_next = f"/p{page + 1}" in body
    return names, has_next
