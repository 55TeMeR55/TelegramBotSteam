"""Каталог GOG: игры, которые есть в GOG. Значок 🎮 и сигнал «появилась в Steam»."""

import re
import unicodedata

CATALOG_URL = "https://catalog.gog.com/v1/catalog"
PUNCT = re.compile(r"[^\w\s]", re.UNICODE)


def normalize(title: str) -> str:
    """Название для сравнения: строчные, без знаков и лишних пробелов."""
    text = (title or "").replace("™", " ").replace("®", " ").replace("©", " ")
    text = unicodedata.normalize("NFKD", text)
    text = PUNCT.sub(" ", text.lower())
    return " ".join(text.split())


def catalog_page(session, offset: int, limit: int = 100) -> tuple:
    """Страница каталога: (названия, total). API иногда отдаёт список вместо dict."""
    try:
        response = session.get(CATALOG_URL,
                               params={"limit": limit, "offset": offset,
                                       "order": "title"}, timeout=60)
        payload = response.json()
    except Exception:
        return [], 0
    if isinstance(payload, list):
        products = payload
        total = 0
    elif isinstance(payload, dict):
        products = payload.get("products", [])
        total = int(payload.get("productCount") or 0)
    else:
        return [], 0
    titles = [p.get("title") for p in products
              if isinstance(p, dict) and p.get("title")]
    return titles, total
