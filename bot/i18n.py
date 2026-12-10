"""Языки сообщений и цены в разных валютах.

Английский: цены в $ и €.
Русский: ₽, ₸, ₴ и $ (страны СНГ).
Курсы берются раз в день с open.er-api.com, при отказе — запасные значения.
"""

import re
from datetime import date

FALLBACK = {"RUB": 92.0, "KZT": 505.0, "UAH": 41.0, "EUR": 0.93, "USD": 1.0,
            "PLN": 4.0, "BRL": 5.5, "TRY": 36.0}
_cache = {}
_cache_day = ""

TEXT = {
    "en": {
        "kind_old": "🕹️ Legacy game — new to Steam",
        "kind_remaster": "♻️ Remaster / remake of an old game",
        "badge_steam": "💜 in your Steam wishlist",
        "badge_library": "✔ already in your library",
        "badge_sg": "🔶 in your stopgame wishlist",
        "badge_gog": "🎮 also in GOG",
        "media": "🎞 {label}",
        "developer": "👷 {name}",
        "publisher": "🏤 {name}",
        "website": "🌐 official site",
        "currency_q": "Which currencies should I show?",
        "currency_line": "💱 currencies: {value}",
        "steam_year": "📅 Steam release: {year} ({age} years ago)",
        "steam_year_short": "📅 Steam release: {year}",
        "released": "📅 {date}",
        "original": "🌐 Original release: {year}",
        "free": "💰 Free to play",
        "price": "💰 {prices}",
        "discount": " ({discount}% off)",
        "blurb": "📝 {text}",
        "blurb_note": "📝 the description is in English (no Russian version)",
        "news": "📉 <b>{name}</b> — delisting news on Steam",
        "gone": "🚫 <b>{name}</b> — the Steam page is gone",
        "gone_2": "the game was removed from the store or hidden",
        "price_gone": "🚫 <b>{name}</b> — no longer for sale",
        "price_gone_2": "the price disappeared from the page",
        "welcome": "<b>Welcome!</b> Choose what I should send you:",
        "tap": "Tap a button to switch it on/off:",
        "on": "on",
        "off": "off",
        "lists": "📋 How to give me your lists",
        "lang_q": "Which language should I write in?",
        "settings": "<b>Your settings</b>",
        "years": "🗓 old games: up to {year}",
        "maxprice": "💰 max price: {value}",
        "any": "any",
        "free_line": "🆓 free games: {flag}",
        "dlc_line": "📦 DLC: {flag}",
        "removal_line": "📉 delisting alerts: {flag}",
        "news_line": "📰 delisting news: {flag}",
        "keywords": "♻️ keywords: {words}",
        "lang_line": "🗒 language: {lang}",
        "media_line": "🎞 media-based games: {flag}",
        "currencies_line": "💱 currencies: {value}",
        "counter_steam": "💜 Steam wishlist: {n} games",
        "counter_sg": "🔶 stopgame wishlist: {n} games",
        "counter_library": "✔ library: {n} games",
        "counter_sent": "📬 messages sent: {n}",
        "counter_watch": "👀 watching: {n} games",
    },
    "ru": {
        "kind_old": "🕹️ Старая игра — новая в Steam",
        "kind_remaster": "♻️ Ремастер / ремейк старой игры",
        "badge_steam": "💜 в вашем списке желаемого Steam",
        "badge_library": "✔ уже в вашей библиотеке",
        "badge_sg": "🔶 в вашем списке желаемого stopgame",
        "badge_gog": "🎮 есть и в GOG",
        "media": "🎞 {label}",
        "developer": "👷 {name}",
        "publisher": "🏤 {name}",
        "website": "🌐 официальный сайт",
        "currency_q": "Какие валюты показывать?",
        "currency_line": "💱 валюты: {value}",
        "steam_year": "📅 релиз в Steam: {year} ({age} лет назад)",
        "steam_year_short": "📅 релиз в Steam: {year}",
        "released": "📅 {date}",
        "original": "🌐 оригинальный релиз: {year}",
        "free": "💰 бесплатно",
        "price": "💰 {prices}",
        "discount": " (скидка {discount}%)",
        "blurb": "📝 {text}",
        "blurb_note": "📝 описание на английском (русской версии нет)",
        "news": "📉 <b>{name}</b> — новости о снятии с продажи в Steam",
        "gone": "🚫 <b>{name}</b> — страница в Steam исчезла",
        "gone_2": "игру убрали из магазина или скрыли",
        "price_gone": "🚫 <b>{name}</b> — больше не продаётся",
        "price_gone_2": "цена пропала со страницы",
        "welcome": "<b>Здравствуйте!</b> Выберите, о чём мне присылать:",
        "tap": "Нажимайте на кнопки, чтобы включать и выключать:",
        "on": "вкл",
        "off": "выкл",
        "lists": "📋 Как передать мне свои списки",
        "lang_q": "На каком языке мне писать?",
        "settings": "<b>Ваши настройки</b>",
        "years": "🗓 старые игры: до {year} года",
        "maxprice": "💰 максимальная цена: {value}",
        "any": "любая",
        "free_line": "🆓 бесплатные игры: {flag}",
        "dlc_line": "📦 DLC: {flag}",
        "removal_line": "📉 уведомления о снятии: {flag}",
        "news_line": "📰 новости о снятии: {flag}",
        "keywords": "♻️ слова-маркеры: {words}",
        "lang_line": "🗒 язык: {lang}",
        "media_line": "🎞 игры по фильмам/книгам/аниме: {flag}",
        "currencies_line": "💱 валюты: {value}",
        "counter_steam": "💜 вишлист Steam: {n} игр",
        "counter_sg": "🔶 вишлист stopgame: {n} игр",
        "counter_library": "✔ библиотека: {n} игр",
        "counter_sent": "📬 отправлено сообщений: {n}",
        "counter_watch": "👀 слежу за {n} играми",
    },
}


def t(lang: str, key: str) -> str:
    return TEXT.get(lang, TEXT["en"]).get(key, TEXT["en"].get(key, key))


def usd_rates(session) -> dict:
    """Курсы к доллару; кэшируются на день."""
    global _cache, _cache_day
    today = date.today().isoformat()
    if _cache and _cache_day == today:
        return _cache
    try:
        response = session.get("https://open.er-api.com/v6/latest/USD", timeout=20)
        rates = response.json().get("rates", {})
        if rates:
            _cache = rates
            _cache_day = today
            return rates
    except Exception:
        pass
    return _cache or FALLBACK


CURRENCIES = {
    "usd": ("$", "США", "USA", "USD"),
    "eur": ("€", "Европа", "Europe", "EUR"),
    "rub": ("₽", "Россия", "Russia", "RUB"),
    "kzt": ("₸", "Казахстан", "Kazakhstan", "KZT"),
    "uah": ("₴", "Украина", "Ukraine", "UAH"),
    "pln": ("zł", "Польша", "Poland", "PLN"),
    "try": ("₺", "Турция", "Turkey", "TRY"),
    "brl": ("R$", "Бразилия", "Brazil", "BRL"),
}
DEFAULT_CURRENCIES = {"ru": ["usd", "rub", "kzt", "uah"], "en": ["usd", "eur"]}

MEDIA_WORDS = {
    "book": ["book", "books", "novel", "novels", "новелла", "книга", "книги", "книг"],
    "movie": ["movie", "movies", "film", "films", "фильм", "фильмы", "фильмов", "кино"],
    "anime": ["anime", "аниме"],
    "cartoon": ["cartoon", "cartoons", "мультфильм", "мультфильмы", "мультик", "мультики"],
    "comic": ["comic", "comics", "комикс", "комиксы"],
    "series": ["series", "сериал", "сериалы", "сериала"],
}
MEDIA_LABEL = {
    "book": ("по книге", "based on a book"),
    "movie": ("по фильму", "based on a film"),
    "anime": ("аниме", "anime"),
    "cartoon": ("по мультфильму", "based on a cartoon"),
    "comic": ("по комиксу", "based on a comic"),
    "series": ("по сериалу", "based on a series"),
}


def _media_pattern(words: list) -> re.Pattern:
    """Слова с левой границей: ловит и форму, и её русские окончания."""
    return re.compile(r"(?<!\w)(?:" + "|".join(re.escape(w) for w in words) + r")",
                      re.UNICODE)


_MEDIA_PATTERNS = {group: _media_pattern(words) for group, words in MEDIA_WORDS.items()}


def detect_media(name: str, extra: list | None = None) -> str | None:
    """Ключ медиа-группы по названию (book/movie/anime/...) или None."""
    lowered = (name or "").lower()
    for group, pattern in _MEDIA_PATTERNS.items():
        if pattern.search(lowered):
            return group
    return None


def media_label(name: str, extra: list | None, lang: str) -> str | None:
    """Медиа-метка по названию: книга, фильм, аниме, мультфильм, комикс, сериал."""
    group = detect_media(name, extra)
    if not group:
        return None
    ru, en = MEDIA_LABEL[group]
    return t(lang, "media").format(label=ru if lang == "ru" else en)


def currency_names(codes: list, lang: str) -> str:
    """Список валют по кодам для показе в /status."""
    names = []
    for code in codes:
        entry = CURRENCIES.get(code)
        if entry:
            names.append(f"{entry[0]} {entry[2] if lang == 'en' else entry[1]}")
    return ", ".join(names)


def price_str(price_usd: float, lang: str, session, codes: list | None = None) -> str:
    """Цены по валютам пользователя, каждая с подписью страны."""
    rates = usd_rates(session)
    codes = codes or DEFAULT_CURRENCIES.get(lang, ["usd"])
    parts = []
    for code in codes:
        entry = CURRENCIES.get(code)
        if not entry:
            continue
        rate = rates.get(entry[3], FALLBACK.get(entry[3], 1.0))
        value = price_usd * rate
        number = money(value)
        label = entry[2] if lang == "en" else entry[1]
        parts.append(f"{entry[0]}{number} ({label})")
    return " · ".join(parts)


def money(number: float) -> str:
    if number >= 1000:
        return f"{int(round(number)):,}".replace(",", " ")
    return f"{number:.2f}"
