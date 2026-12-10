"""Тексты сообщений на английском и русском."""

import html
from urllib.parse import quote

from .i18n import media_label, price_str, t
from .steamapi import clean

KIND_LABEL = {"old": "kind_old", "remaster": "kind_remaster"}
BADGE_KEYS = {"steam": "badge_steam", "library": "badge_library", "sg": "badge_sg"}


def app_url(appid: int) -> str:
    return f"https://store.steampowered.com/app/{appid}/"


def company_link(name: str, kind: str, lang: str) -> str:
    """Ссылка «что ещё они делали»: stopgame для русского, Steam-поиск для английского."""
    clean_name = name.split(",")[0].strip()
    quoted = quote(clean_name)
    if lang == "ru":
        return (f'<a href="https://stopgame.ru/games?text={quoted}">'
                f"{html.escape(clean_name)}</a>")
    return (f'<a href="https://store.steampowered.com/search/?term={quoted}">'
            f"{html.escape(clean_name)}</a>")


def app_message(info: dict, lang: str = "en", session=None,
                currencies: list | None = None) -> str:
    lines = [f"<b>{html.escape(info['name'])}</b>", t(lang, KIND_LABEL[info["kind"]])]

    media = info.get("media_label") or media_label(info["name"], info.get("media_words"), lang)
    if media:
        lines.append(media)

    badges = info.get("badges")
    if badges:
        lines.append("  ·  ".join(badges))

    if info.get("year"):
        if info.get("age_years") and info["age_years"] > 1:
            lines.append(t(lang, "steam_year").format(year=info["year"],
                                                       age=info["age_years"]))
        else:
            lines.append(t(lang, "steam_year_short").format(year=info["year"]))
    elif info.get("released_str"):
        lines.append(t(lang, "released").format(date=html.escape(clean(info["released_str"]))))

    if info.get("original_year"):
        lines.append(t(lang, "original").format(year=info["original_year"]))

    tags = info.get("steam_tags")
    if tags:
        lines.append("🏷 " + ", ".join(tags))

    if info.get("genres"):
        lines.append("🎭 " + ", ".join(info["genres"][:6]))

    if info.get("is_free"):
        lines.append(t(lang, "free"))
    elif info.get("price_usd") is not None:
        line = t(lang, "price").format(
            prices=price_str(info["price_usd"], lang, session, currencies))
        if info.get("discount_percent"):
            line += t(lang, "discount").format(discount=info["discount_percent"])
        lines.append(line)

    if info.get("developer"):
        dev = clean(info["developer"])
        lines.append(t(lang, "developer").format(name=company_link(dev, "dev", lang)))

    if info.get("publisher"):
        pub = clean(info["publisher"])
        lines.append(t(lang, "publisher").format(name=company_link(pub, "pub", lang)))

    if info.get("website"):
        lines.append(f'<a href="{html.escape(info["website"])}">'
                     f"{t(lang, 'website')}</a>")

    blurb = info.get("blurb")
    if blurb:
        lines.append(t(lang, "blurb").format(text=html.escape(blurb)))
    if info.get("blurb_note"):
        lines.append(t(lang, "blurb_note"))

    lines.append(f"🔗 {app_url(info['appid'])}")
    return "\n".join(lines)


def news_message(name: str, item: dict, lang: str = "en") -> str:
    lines = [t(lang, "news").format(name=html.escape(name)), html.escape(item["title"])]
    if item.get("date"):
        lines.append("📅 " + html.escape(item["date"]))
    lines.append(f"🔗 {item['link']}")
    return "\n".join(lines)


def removal_message(name: str, appid: int, reason: str, lang: str = "en") -> str:
    if reason == "card":
        lines = [t(lang, "gone").format(name=html.escape(name)), t(lang, "gone_2")]
    else:
        lines = [t(lang, "price_gone").format(name=html.escape(name)), t(lang, "price_gone_2")]
    lines.append(f"🔗 {app_url(appid)}")
    return "\n".join(lines)


def help_message(lang: str = "en") -> str:
    if lang == "ru":
        return "\n".join([
            "<b>Бот старых игр Steam</b>",
            "Присылаю старые игры, ремастеры и ремейки, слежу за вашими списками.",
            "",
            "<b>Команды</b>",
            "<code>/lang ru</code> — писать по-русски, <code>/lang en</code> — по-английски",
            "<code>/wishlist &lt;ссылка&gt;</code> — ссылка на публичный вишлист Steam",
            "<code>/csv</code> — пришлите файл экспорта вишлиста Steam",
            "<code>/stopgame &lt;ссылка&gt;</code> — вишлист stopgame.ru",
            "<code>/library steamcommunity.com/id/&lt;ник&gt;</code> — отметки «в библиотеке»",
            "<code>/key &lt;ключ&gt;</code> — ваш ключ Steam Web API (шифруется)",
            "<code>/years 2013</code> — старые игры: релиз до этого года",
            "<code>/keywords remaster, remake</code> — слова-маркеры ремастеров",
            "<code>/price 15</code> — максимальная цена в $, 0 = любая",
            "<code>/currency usd, rub, kzt</code> — валюты цен (usd, eur, rub, kzt, uah, pln, try, brl)",
            "<code>/free off</code> · <code>/dlc on</code> · <code>/news on</code> · <code>/remove off</code>",
            "<code>/status</code> — ваши настройки",
            "<code>/sent</code> — последние отправленные игры",
            "<code>/reset</code> — обнулить список отправленного (игры придут снова)",
            "<code>/clear</code> — удалить мои сообщения из этого чата",
            "<code>/stop</code> — перестать присылать сообщения",
        ])
    return "\n".join([
        "<b>Steam legacy games bot</b>",
        "I send old games, remasters and remakes, and watch your lists.",
        "",
        "<b>Commands</b>",
        "<code>/lang ru</code> — write in Russian, <code>/lang en</code> — in English",
        "<code>/wishlist &lt;link&gt;</code> — your public Steam wishlist link",
        "<code>/csv</code> — attach the Steam wishlist export file",
        "<code>/stopgame &lt;link&gt;</code> — your stopgame.ru wishlist",
        "<code>/library steamcommunity.com/id/&lt;name&gt;</code> — marks games you own",
        "<code>/key &lt;key&gt;</code> — your Steam web API key (stored encrypted)",
        "<code>/years 2013</code> — games released up to this year count as old",
        "<code>/keywords remaster, remake</code> — words that mark a remaster",
        "<code>/price 15</code> — max price in $, 0 = any price",
        "<code>/currency usd, rub, kzt</code> — price currencies (usd, eur, rub, kzt, uah, pln, try, brl)",
        "<code>/free off</code> · <code>/dlc on</code> · <code>/news on</code> · <code>/remove off</code>",
        "<code>/status</code> — what I know about you",
        "<code>/sent</code> — the last games I sent",
        "<code>/reset</code> — clear the sent list, games will come again",
        "<code>/clear</code> — delete my messages from this chat",
        "<code>/stop</code> — stop sending messages",
    ])


def status_message(bag, counters: dict, lang: str = "en") -> str:
    settings = bag.settings()
    on, off = t(lang, "on"), t(lang, "off")
    from .i18n import CURRENCIES, DEFAULT_CURRENCIES, currency_names
    codes = settings.get("currencies") or DEFAULT_CURRENCIES.get(lang, ["usd"])
    lines = [
        t(lang, "settings"),
        t(lang, "years").format(year=settings.get("old_max_year", 2013)),
        t(lang, "maxprice").format(
            value=settings.get("max_price_usd") or t(lang, "any")),
        t(lang, "free_line").format(flag=on if settings.get("include_free") else off),
        t(lang, "dlc_line").format(flag=on if settings.get("include_dlc") else off),
        t(lang, "media_line").format(
            flag=on if settings.get("notify_media", True) else off),
        t(lang, "removal_line").format(
            flag=on if settings.get("notify_removal", True) else off),
        t(lang, "news_line").format(flag=on if settings.get("notify_news", True) else off),
    ]
    words = settings.get("remaster_keywords")
    if words:
        lines.append(t(lang, "keywords").format(words=", ".join(words)))
    lines.append(t(lang, "lang_line").format(lang=settings.get("lang", "en")))
    lines.append(t(lang, "currencies_line").format(value=currency_names(codes, lang)))
    lines.append("")
    lines.append(t(lang, "counter_steam").format(n=counters["steam_wl"]))
    lines.append(t(lang, "counter_sg").format(n=counters["sg_wl"]))
    lines.append(t(lang, "counter_library").format(n=counters["library"]))
    lines.append(t(lang, "counter_sent").format(n=counters["sent"]))
    lines.append(t(lang, "counter_watch").format(n=counters["watched"]))
    return "\n".join(lines)


def confirm_message(text: str, lang: str = "en") -> str:
    return "✅ " + text


def onboarding_message(lang: str = "en") -> str:
    if lang == "ru":
        return "\n".join([
            "<b>Здравствуйте!</b> Я присылаю старые игры, ремастеры и ремейки из Steam.",
            "",
            "Значки в сообщениях: 💜 вишлист Steam, ✔ уже в библиотеке, 🔶 вишлист stopgame. "
            "Чтобы они появились, пришлите мне:",
            "1. вишлист Steam <b>файлом</b> (Steam → Список желаемого → «Экспортировать список "
            "желаемого»), или “/wishlist &lt;ссылка&gt;”, если он публичный;",
            "2. “/stopgame &lt;ссылка на вишлист stopgame.ru&gt;”;",
            "3. “/library steamcommunity.com/id/&lt;ваш ник&gt;” и "
            "“/key &lt;ключ Steam Web API&gt;” (Steam → Account → Developer → My API Key).",
            "",
            "Фильтры: `/years 2013` · `/keywords remake, remaster` · `/price 15` · "
            "`/currency usd, rub` · `/free off` · `/dlc on` · `/news on` · `/remove off` · "
            "`/status` · `/sent` · `/reset` · `/clear` · `/stop`",
            "",
            "Отправьте /start ещё раз, чтобы увидеть этот список.",
        ])
    return "\n".join([
        "<b>Welcome!</b> I send legacy games, remasters and remakes from Steam, "
        "and watch your lists.",
        "",
        "Badges in my messages — 💜 Steam wishlist, ✔ in your library, "
        "🔶 stopgame wishlist. To get them, send me:",
        "1. your Steam wishlist as a <b>file</b> (Steam → Wishlist → Export wishlist), "
        "or “/wishlist &lt;link&gt;” if it is public;",
        "2. “/stopgame &lt;stopgame.ru wishlist link&gt;”;",
        "3. “/library steamcommunity.com/id/&lt;your name&gt;” and "
        "“/key &lt;Steam web API key&gt;” (Steam → Account → Developer → My API Key).",
        "",
        "Your filters: `/years 2013` · `/keywords remake, remaster` · `/price 15` · "
        "`/currency usd, rub` · `/free off` · `/dlc on` · `/news on` · `/remove off` · "
        "`/status` · `/sent` · `/reset` · `/clear` · `/stop`",
        "",
        "Send /start again any time to see this list.",
    ])


TOGGLES = {
    "old": ("en", "🕹️ Old Steam games", "ru", "🕹️ Старые игры Steam", "notify_old"),
    "remaster": ("en", "♻️ Remakes &amp; remasters", "ru", "♻️ Ремейки и ремастеры",
                 "notify_remaster"),
    "media": ("en", "🎞 Media-based games", "ru", "🎞 Игры по фильмам/книгам/аниме",
              "notify_media"),
    "removal": ("en", "🚫 Delisting alerts", "ru", "🚫 Снятие с продажи", "notify_removal"),
}


def label_for(key: str, lang: str) -> str:
    entry = TOGGLES[key]
    return entry[1] if lang == "en" else entry[3]


def menu_message(settings: dict) -> tuple:
    """Текст + inline-кнопки выбора, о чём сообщать, и язык."""
    lang = settings.get("lang", "en")
    lines = [t(lang, "welcome"), "", t(lang, "tap")]
    keyboard = []
    for key, entry in TOGGLES.items():
        setting = entry[4]
        state_on = bool(settings.get(setting, True))
        label = label_for(key, lang)
        suffix = t(lang, "on") if state_on else t(lang, "off")
        lines.append(f"· {label}: <b>{suffix}</b>")
        keyboard.append([{"text": f"{label}: {suffix}", "callback_data": f"toggle:{key}"}])
    lines.append("")
    lines.append(t(lang, "lang_q"))
    keyboard.append([{"text": "🇬🇧 English", "callback_data": "lang:en"},
                     {"text": "🇷🇺 Русский", "callback_data": "lang:ru"}])
    from .i18n import CURRENCIES, DEFAULT_CURRENCIES
    codes = settings.get("currencies") or DEFAULT_CURRENCIES.get(lang, ["usd"])
    lines.append("")
    lines.append(t(lang, "currency_q"))
    cur_row = []
    for code in CURRENCIES:
        symbol = CURRENCIES[code][0]
        mark = "✅ " if code in codes else ""
        cur_row.append({"text": f"{mark}{symbol}", "callback_data": f"cur:{code}"})
    keyboard.append(cur_row[:4])
    keyboard.append(cur_row[4:])
    keyboard.append([{"text": t(lang, "lists"), "callback_data": "help"}])
    return "\n".join(lines), keyboard
