"""Клиент Steam: страницы поиска, карточки игр, RSS новостей, свежие релизы."""

import html
import json
import logging
import re
import time
import xml.etree.ElementTree as ET

import requests

SEARCH_URL = "https://store.steampowered.com/search/results/"
FEATURED_URL = "https://store.steampowered.com/api/featuredcategories/"
DETAILS_URL = "https://store.steampowered.com/api/appdetails"
STORESEARCH_URL = "https://store.steampowered.com/api/storesearch/"
RSS_URL = "https://store.steampowered.com/feeds/news/app/{appid}/"

# карточка результата поиска: appid + теги, потом заголовок
CARD_RE = re.compile(r'data-ds-appid="(\d+)"[^>]*data-ds-itemkey="[^"]+"\s+data-ds-tagids="(\[[^\]]*\])"')
TITLE_RE = re.compile(r'<span class="title">\s*(.*?)\s*</span>', re.S)

log = logging.getLogger("steambot.steam")


def chunks(items, size: int):
    items = list(items)
    for start in range(0, len(items), size):
        yield items[start:start + size]


def clean(text: str) -> str:
    return html.unescape(TAG_RE.sub("", text or "")).strip()


TAG_RE = re.compile(r"<[^>]+>")


class SteamApi:
    def __init__(self, lang: str = "english", cc: str = "US",
                 sleep: float = 0.25, retries: int = 3,
                 session: requests.Session | None = None):
        self.session = session or requests.Session()
        self.session.headers.update({"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"})
        self.lang = lang
        self.cc = cc
        self.sleep = sleep
        self.retries = retries

    # --- низкоуровневый запрос -----------------------------------------
    def _get(self, url: str, params: dict, timeout: int = 60):
        for attempt in range(self.retries):
            try:
                response = self.session.get(url, params=params, timeout=timeout)
                if response.status_code == 429:
                    time.sleep(10 * (attempt + 1))
                    continue
                response.raise_for_status()
                return response
            except requests.RequestException as exc:
                log.debug("запрос %s упал: %s", url, exc)
                if attempt == self.retries - 1:
                    return None
                time.sleep(2 ** attempt)
        return None

    # --- страницы поиска стора -----------------------------------------
    def search_page(self, page: int, sort_by: str = "Released_DESC",
                    tags: str | int | None = None, term: str | None = None,
                    filter_type: str = "game") -> list:
        """Одна страница результатов поиска: [{appid, title, tag_ids}]."""
        params = {"count": 25, "page": int(page), "sort_by": sort_by, "filter": filter_type}
        if tags is not None:
            params["tags"] = str(tags)
        if term:
            params["term"] = term
        response = self._get(SEARCH_URL, params)
        if response is None:
            return []
        body = response.content.decode("utf-8", "replace")
        cards = [(int(m.group(1)), json.loads(m.group(2)))
                 for m in CARD_RE.finditer(body)]
        titles = [html.unescape(t) for t in TITLE_RE.findall(body)]
        out = []
        for i, (appid, tag_ids) in enumerate(cards):
            out.append({
                "appid": appid,
                "title": titles[i] if i < len(titles) else None,
                "tag_ids": tag_ids,
            })
        return out

    def scan(self, pages: int, **params) -> list:
        """Несколько страниц поиска подряд."""
        found = []
        for page in range(1, max(1, int(pages)) + 1):
            found.extend(self.search_page(page, **params))
            time.sleep(self.sleep)
        return found

    # --- свежие релизы на главной стора ---------------------------------
    def featured_new_releases(self) -> list:
        response = self._get(FEATURED_URL, {"cc": self.cc, "l": self.lang})
        if response is None:
            return []
        try:
            payload = response.json()
        except ValueError:
            return []
        items = payload.get("new_releases", {}).get("items", [])
        return [{"appid": int(item["id"]), "title": item.get("name")}
                for item in items if item.get("id")]

    # --- поиск по названию (для списка слежения) ------------------------
    def find_by_name(self, term: str) -> list:
        response = self._get(STORESEARCH_URL, {"term": term, "cc": self.cc, "l": self.lang})
        if response is None:
            return []
        try:
            payload = response.json()
        except ValueError:
            return []
        return [{"appid": int(item["id"]), "title": item.get("name")}
                for item in payload.get("items", []) if item.get("id")]

    # --- карточки игр ---------------------------------------------------
    def get_app_details(self, appids) -> dict:
        """Карточки игр: {appid: data}. Steam не отдаёт несколько appid сразу."""
        result = {}
        for appid in appids:
            response = self._get(DETAILS_URL, {
                "appids": int(appid), "cc": self.cc, "l": self.lang,
            }, timeout=30)
            if response is None:
                continue
            try:
                payload = response.json()
            except ValueError:
                continue
            entry = payload.get(str(appid))
            if entry and entry.get("success") and isinstance(entry.get("data"), dict):
                result[int(appid)] = entry["data"]
            time.sleep(self.sleep)
        return result

    # --- новости конкретной игры ----------------------------------------
    def get_news(self, appid: int, pagesize: int = 15) -> list:
        response = self._get(RSS_URL.format(appid=appid), {
            "cc": self.cc, "gl": self.cc, "filter": "news",
            "pagesize": pagesize, "capturereports": 1,
        }, timeout=30)
        if response is None:
            return []
        try:
            root = ET.fromstring(response.content)
        except ET.ParseError:
            return []
        items = []
        for item in root.iter("item"):
            guid = clean(_text(item, "guid"))
            if not guid:
                continue
            items.append({
                "guid": guid,
                "title": clean(_text(item, "title")),
                "link": clean(_text(item, "link")),
                "date": clean(_text(item, "pubDate")),
            })
        return items


def _text(item, tag: str) -> str:
    node = item.find(tag)
    return node.text if node is not None and node.text else ""
