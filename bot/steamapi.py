"""Клиент Steam: страницы поиска (все релизы), карточки игр, RSS, поиск по имени."""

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

TAG_RE = re.compile(r"<[^>]+>")
TITLE_RE = re.compile(r'<span class="title">\s*(.*?)\s*</span>', re.S)
RELEASE_RE = re.compile(r'<div class="search_released[^"]*">\s*(.*?)\s*</div>', re.S)
PRICE_RE = re.compile(r'data-price-final="(\d+)"')
DISCOUNT_RE = re.compile(r'data-discount="(\d+)"')
TAGIDS_RE = re.compile(r'data-ds-tagids="(\[[^\]]*\])"')
CAPSULE_RE = re.compile(r'src="(https://[^"]+capsule_231x87[^"]+)"')

log = logging.getLogger("steambot.steam")


def clean(text: str) -> str:
    return html.unescape(TAG_RE.sub("", text or "")).strip()


def chunks(items, size: int):
    items = list(items)
    for start in range(0, len(items), size):
        yield items[start:start + size]


def parse_cards(body: str) -> list:
    """Карточки страницы поиска: appid, название, дата релиза, цена, скидка, теги, картинка."""
    cards = []
    for part in body.split('data-ds-appid="')[1:]:
        head = part.split('"', 1)[0]
        if not head.isdigit():
            continue
        seg = part[:1600]
        card = {"appid": int(head)}
        title = TITLE_RE.search(seg)
        card["title"] = html.unescape(clean(title.group(1))) if title else None
        released = RELEASE_RE.search(seg)
        card["released"] = html.unescape(clean(released.group(1))) if released else None
        price = PRICE_RE.search(seg)
        card["price_cents"] = int(price.group(1)) if price else None
        discount = DISCOUNT_RE.search(seg)
        card["discount"] = int(discount.group(1)) if discount else 0
        tagids = TAGIDS_RE.search(seg)
        card["tag_ids"] = json.loads(tagids.group(1)) if tagids else []
        capsule = CAPSULE_RE.search(seg)
        card["capsule"] = capsule.group(1) if capsule else None
        cards.append(card)
    return cards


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

    # --- страница результатов поиска ------------------------------------
    def search_cards(self, start: int, sort_by: str = "Released_DESC",
                     tags: str | int | None = None, term: str | None = None,
                     filter_type: str = "game") -> list:
        params = {"count": 25, "start": int(start), "numperpage": 25,
                  "sort_by": sort_by, "filter": filter_type,
                  "cc": self.cc, "l": self.lang}
        if tags is not None:
            params["tags"] = str(tags)
        if term:
            params["term"] = term
        response = self._get(SEARCH_URL, params)
        if response is None:
            return None          # запрос не прошёл — это не конец списка
        return parse_cards(response.content.decode("utf-8", "replace"))

    def crawl(self, start: int, pages: int, **params) -> tuple:
        """pages страниц по 25 карточек, начиная с позиции start.
        Возвращает (карточки, следующая позиция); позиция 0 означает конец списка."""
        found = []
        position = int(start)
        for _ in range(max(0, int(pages))):
            cards = self.search_cards(position, **params)
            if cards is None:
                return found, position      # сбой: позицию не трогаем, повторим в следующий раз
            if not cards:
                return found, 0             # страница пуста — список закончился
            found.extend(cards)
            position += 25
            time.sleep(self.sleep)
        return found, position

    # --- свежие релизы на главной ---------------------------------------
    def featured_new_releases(self) -> list:
        response = self._get(FEATURED_URL, {"cc": self.cc, "l": self.lang})
        if response is None:
            return []
        try:
            payload = response.json()
        except ValueError:
            return []
        items = payload.get("new_releases", {}).get("items", [])
        return [{"appid": int(item["id"]), "title": item.get("name"),
                 "price_cents": item.get("final_price"),
                 "discount": item.get("discount_percent", 0),
                 "capsule": item.get("small_capsule_image"),
                 "released": None, "tag_ids": []}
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

    def get_localized(self, appids, lang: str) -> dict:
        """appdetails в другом языке магазина; пусто, если локализации нет."""
        result = {}
        for appid in appids:
            response = self._get(DETAILS_URL, {
                "appids": int(appid), "cc": self.cc, "l": lang,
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

    # --- новости игры ---------------------------------------------------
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
