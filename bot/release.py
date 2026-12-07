"""Год оригинального релиза игры из Википедии.

Steam показывает дату появления в сторе, а игра могла выйти в 1998 и
появиться в Steam в 2008, поэтому год оригинального релиза берём из
Википедии: ищем статью по названию и читаем поле released из инфобокса.
"""

import logging
import re
from urllib.parse import quote

import requests

log = logging.getLogger("steambot")

SEARCH_URL = "https://en.wikipedia.org/w/api.php"
HTML_URL = "https://en.wikipedia.org/api/rest_v1/page/html/{title}"
YEAR_RE = re.compile(r"(19[7-9]\d|20\d\d)")
JSON_RELEASE_RE = re.compile(r'"released[^"]*"\s*:\s*\{"wt"\s*:\s*"(.*?)"\}', re.S)
WIKI_RELEASE_RE = re.compile(r"\|\s*(Released|Release)\s*=\s*(.+)", re.I)
HTML_RELEASE_RE = re.compile(r"Released[^<]*<\/th>\s*<td[^>]*>(.*?)<\/td>", re.S | re.I)

# Википедия не отдаёт ответы браузерному агенту, нужен агент с контактом
wiki_session = requests.Session()
wiki_session.headers.update({"User-Agent": "SteamBot/1.0 (GitHub: 55TeMeR55/TelegramBotSteam)"})


def _best_title(name: str, session: requests.Session = wiki_session) -> str | None:
    try:
        response = session.get(SEARCH_URL, params={
            "action": "query", "list": "search", "srsearch": name,
            "format": "json", "limit": 5, "namespace": 0,
        }, timeout=30)
        hits = response.json().get("query", {}).get("search", [])
    except (requests.RequestException, ValueError):
        return None
    lowered = name.lower()
    for hit in hits:
        title = hit.get("title", "")
        if lowered and lowered in title.lower().replace(" (video game)", ""):
            return title
    return None


def _years(chunk: str, today_year: int) -> int | None:
    years = [int(y) for y in YEAR_RE.findall(chunk) if int(y) <= today_year]
    return min(years) if years else None


def release_year(name: str, session: requests.Session = wiki_session,
                today_year: int = 2026) -> tuple:
    """(год, название статьи) — год оригинального релиза, если нашли."""
    title = _best_title(name, wiki_session)
    if not title:
        return None, None
    try:
        response = wiki_session.get(HTML_URL.format(title=quote(title)), timeout=30)
        body = response.text
    except requests.RequestException:
        return None, title

    for chunk in JSON_RELEASE_RE.findall(body):
        year = _years(chunk.replace("\\", ""), today_year)
        if year:
            return year, title
    for chunk in HTML_RELEASE_RE.findall(body):
        year = _years(re.sub(r"<[^>]+>", " ", chunk), today_year)
        if year:
            return year, title
    for line in body.splitlines():
        match = WIKI_RELEASE_RE.match(line.strip())
        if match:
            year = _years(match.group(2), today_year)
            if year:
                return year, title
    return None, title
