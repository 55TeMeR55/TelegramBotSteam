"""Языки сообщений и цены в разных валютах.

Английский: цены в $ и €.
Русский: ₽, ₸, ₴ и $ (страны СНГ).
Курсы берются раз в день с open.er-api.com, при отказе — запасные значения.
"""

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
        "steam_year": "📅 Steam release: {year} ({age} years ago)",
        "steam_year_short": "📅 Steam release: {year}",
        "released": "📅 {date}",
        "original": "🌐 Original release: {year}",
        "free": "💰 Free to play",
        "price": "💰 {prices}",
        "discount": " ({discount}% off)",
        "publisher": "🏤 Publisher: {name}",
        "blurb": "📝 {text}",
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
        "steam_year": "📅 релиз в Steam: {year} ({age} лет назад)",
        "steam_year_short": "📅 релиз в Steam: {year}",
        "released": "📅 {date}",
        "original": "🌐 оригинальный релиз: {year}",
        "free": "💰 бесплатно",
        "price": "💰 {prices}",
        "discount": " (скидка {discount}%)",
        "publisher": "🏤 издатель: {name}",
        "blurb": "📝 {text}",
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


def money(number: float) -> str:
    if number >= 1000:
        return f"{int(round(number)):,}".replace(",", " ")
    return f"{number:.2f}"


def price_str(price_usd: float, lang: str, session) -> str:
    """Цены в валютах, удобных языку пользователя."""
    rates = usd_rates(session)
    if lang == "ru":
        parts = [f"₽{money(price_usd * rates.get('RUB', FALLBACK['RUB']))}",
                 f"₸{money(price_usd * rates.get('KZT', FALLBACK['KZT']))}",
                 f"₴{money(price_usd * rates.get('UAH', FALLBACK['UAH']))}",
                 f"${price_usd:.2f}"]
        return " · ".join(parts)
    eur = price_usd * rates.get("EUR", FALLBACK["EUR"])
    return f"${price_usd:.2f} · €{eur:.2f}"
