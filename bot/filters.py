"""Фильтры: какие карточки Steam интересны пользователю."""

import re
from datetime import datetime, timezone

from .i18n import detect_media
from .steamapi import clean

YEAR_RE = re.compile(r"(19|20)\d{2}")

# Steam-теги стора: id -> человекочитаемое имя
KNOWN_TAGS = {
    5708: "Remake",
    1693: "Classic",
    14720: "Nostalgia",
}


def parse_release_year(data: dict) -> int | None:
    raw = (data.get("release_date") or {}).get("date", "")
    match = YEAR_RE.search(raw)
    return int(match.group(0)) if match else None


def genre_names(data: dict) -> list:
    """appdetails отдаёт жанры то списком строк, то списком {'description': ...}."""
    names = []
    for genre in data.get("genres") or []:
        if isinstance(genre, dict):
            names.append(str(genre.get("description") or genre.get("category") or ""))
        else:
            names.append(str(genre))
    return [n for n in names if n]


def price_info(data: dict) -> tuple:
    """(цена, скидка в %) по price_overview. Steam отдаёт поля initial/final."""
    overview = data.get("price_overview") or {}
    price = overview.get("final", overview.get("final_price"))
    if price is None:
        return None, None
    return price / 100.0, overview.get("discount_percent")


def classify_card(card: dict, cfg: dict, today_year: int) -> str | None:
    """Быстрая проверка карточки страницы поиска: kind = old / remaster / None.

    Дешёвый фильтр перед обращением к appdetails: имя, теги, год релиза, цена.
    """
    name = card.get("title") or ""
    lowered = name.lower()

    if any(word.lower() in lowered for word in cfg.get("blacklist_keywords", [])):
        return None

    if card.get("price_cents") in (0, None) and not cfg.get("include_free"):
        return None

    year = None
    match = YEAR_RE.search(card.get("released") or "")
    if match:
        year = int(match.group(0))

    tags = {int(t) for t in (card.get("tag_ids") or [])}
    wanted = {int(t) for t in cfg.get("remake_tag_ids", KNOWN_TAGS)}
    keyword_hit = any(word.lower() in lowered for word in cfg.get("remaster_keywords", []))

    if tags & wanted or keyword_hit:
        return "remaster" if cfg.get("notify_remaster", True) else None
    if year is not None and year <= int(cfg.get("old_max_year", 2013)):
        return "old" if cfg.get("notify_old", True) else None
    return None


def classify(appid: int, data: dict, cfg: dict, today_year: int,
            tag_ids: list | None = None) -> dict | None:
    """Возвращает карточку-хит или None. kind: old / remaster."""
    if not data:
        return None

    app_type = data.get("type")
    if app_type == "dlc":
        if not cfg.get("include_dlc"):
            return None
    elif app_type != "game":
        return None

    name = data.get("name") or ""
    lowered = name.lower()

    if any(word.lower() in lowered for word in cfg.get("blacklist_keywords", [])):
        return None

    genres = genre_names(data)
    lowered_genres = {g.lower() for g in genres}

    excluded = {g.lower() for g in cfg.get("exclude_genres", [])}
    if lowered_genres & excluded:
        return None

    interests = {g.lower() for g in cfg.get("interest_genres", [])}
    if interests and not (lowered_genres & interests):
        return None

    is_free = bool(data.get("is_free"))
    if is_free and not cfg.get("include_free"):
        return None

    price, discount = price_info(data)
    max_price = cfg.get("max_price_usd")
    if max_price and price is not None and price > max_price:
        return None

    tags = [int(t) for t in (tag_ids or [])]
    steam_tags = [KNOWN_TAGS[t] for t in tags if t in KNOWN_TAGS]
    wanted_tags = {int(t) for t in cfg.get("remake_tag_ids", KNOWN_TAGS)}
    matched_tags = [KNOWN_TAGS[t] for t in tags if int(t) in wanted_tags and t in KNOWN_TAGS]

    year = parse_release_year(data)
    keyword_hit = any(word.lower() in lowered for word in cfg.get("remaster_keywords", []))

    if not cfg.get("notify_media", True) and detect_media(name, cfg.get("media_words")):
        return None

    kinds = []
    if year is not None and year <= int(cfg.get("old_max_year", 2013)) and cfg.get("notify_old", True):
        kinds.append("old")
    if (matched_tags or keyword_hit) and cfg.get("notify_remaster", True):
        kinds.append("remaster")
    if not kinds:
        return None

    return {
        "appid": appid,
        "name": name,
        "kind": "remaster" if "remaster" in kinds else "old",
        "year": year,
        "age_years": (today_year - year) if year else None,
        "genres": genres,
        "price_usd": price,
        "discount_percent": discount,
        "is_free": is_free,
        "header_image": data.get("header_image"),
        "released_str": (data.get("release_date") or {}).get("date"),
        "developer": ", ".join(data.get("developers") or []) or None,
        "publisher": ", ".join(data.get("publishers") or []) or None,
        "website": data.get("website") or None,
        "steam_tags": matched_tags,
        "blurb": clean(data.get("short_description") or data.get("about_the_game") or "")[:280],
    }


def current_year() -> int:
    return datetime.now(timezone.utc).year
