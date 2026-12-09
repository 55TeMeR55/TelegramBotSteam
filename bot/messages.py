"""English message texts for Telegram."""

import html

from .steamapi import clean

KIND_LABEL = {
    "old": "🕹️ Legacy game — new to Steam",
    "remaster": "♻️ Remaster / remake of an old game",
}

BADGE_LABELS = {
    "steam_wl": "💜 in your Steam wishlist",
    "library": "✔ already in your library",
    "sg_wl": "🔶 in your stopgame wishlist",
}


def app_url(appid: int) -> str:
    return f"https://store.steampowered.com/app/{appid}/"


def app_message(info: dict) -> str:
    lines = [f"<b>{html.escape(info['name'])}</b>", KIND_LABEL[info["kind"]]]

    badges = info.get("badges")
    if badges:
        lines.append("  ·  ".join(badges))

    if info.get("year"):
        if info.get("age_years") and info["age_years"] > 1:
            lines.append(f"📅 Steam release: {info['year']} ({info['age_years']} years ago)")
        else:
            lines.append(f"📅 Steam release: {info['year']}")
    elif info.get("released_str"):
        lines.append(f"📅 {html.escape(clean(info['released_str']))}")

    if info.get("original_year"):
        lines.append(f"🌐 Original release: {info['original_year']}")

    tags = info.get("steam_tags")
    if tags:
        lines.append("🏷 " + ", ".join(tags))

    if info.get("genres"):
        lines.append("🎭 " + ", ".join(info["genres"][:6]))

    if info.get("is_free"):
        lines.append("💰 Free to play")
    elif info.get("price_usd") is not None:
        if info.get("discount_percent"):
            lines.append(f"💰 ${info['price_usd']:.2f} ({info['discount_percent']}% off)")
        else:
            lines.append(f"💰 ${info['price_usd']:.2f}")

    if info.get("developer"):
        lines.append("👷 " + html.escape(clean(info["developer"])))

    if info.get("publisher"):
        lines.append("🏤 Publisher: " + html.escape(clean(info["publisher"])))

    blurb = info.get("blurb")
    if blurb:
        lines.append("📝 " + html.escape(blurb))

    lines.append(f"🔗 {app_url(info['appid'])}")
    return "\n".join(lines)


def news_message(name: str, item: dict) -> str:
    lines = [
        f"📉 <b>{html.escape(name)}</b> — delisting news on Steam",
        html.escape(item["title"]),
    ]
    if item.get("date"):
        lines.append("📅 " + html.escape(item["date"]))
    lines.append(f"🔗 {item['link']}")
    return "\n".join(lines)


def removal_message(name: str, appid: int, reason: str) -> str:
    if reason == "card":
        lines = [f"🚫 <b>{html.escape(name)}</b> — the Steam page is gone",
                 "the game was removed from the store or hidden"]
    else:
        lines = [f"🚫 <b>{html.escape(name)}</b> — no longer for sale",
                 "the price disappeared from the page"]
    lines.append(f"🔗 {app_url(appid)}")
    return "\n".join(lines)


def help_message() -> str:
    return "\n".join([
        "<b>Steam legacy games bot</b>",
        "I send old games, remasters and remakes, and watch your lists.",
        "",
        "<b>Commands</b>",
        "<code>/wishlist &lt;link&gt;</code> — your public Steam wishlist link",
        "<code>/stopgame &lt;name&gt;</code> — your stopgame.ru wishlist owner",
        "<code>/library &lt;key&gt;</code> — Steam web API key, I mark games you own",
        "<code>/years 2013</code> — games released up to this year count as old",
        "<code>/keywords remaster, remake</code> — words that mark a remaster",
        "<code>/price 15</code> — max price in $, 0 = any price",
        "<code>/free off</code> — skip free-to-play games",
        "<code>/dlc on</code> — include DLC in results",
        "<code>/news on</code> — delisting news for your list",
        "<code>/status</code> — what I know about you",
        "<code>/stop</code> — stop sending messages",
    ])


def status_message(bag, counters: dict) -> str:
    settings = bag.settings()
    lines = [
        "<b>Your settings</b>",
        f"🗓 old games: up to {settings.get('old_max_year', 2013)}",
        f"💰 max price: {settings.get('max_price_usd') or 'any'}",
        f"🆓 free games: {'on' if settings.get('include_free') else 'off'}",
        f"📦 DLC: {'on' if settings.get('include_dlc') else 'off'}",
        f"📉 delisting alerts: {'on' if settings.get('notify_removal', True) else 'off'}",
        f"📰 delisting news: {'on' if settings.get('notify_news', True) else 'off'}",
    ]
    words = settings.get("remaster_keywords")
    if words:
        lines.append("♻️ keywords: " + ", ".join(words))
    lines.append("")
    lines.append(f"💜 Steam wishlist: {counters['steam_wl']} games")
    lines.append(f"🔶 stopgame wishlist: {counters['sg_wl']} games")
    lines.append(f"✔ library: {counters['library']} games")
    lines.append(f"📬 messages sent: {counters['sent']}")
    lines.append(f"👀 watching: {counters['watched']} games")
    return "\n".join(lines)


def confirm_message(text: str) -> str:
    return "✅ " + text


def onboarding_message() -> str:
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
        "`/free off` · `/dlc on` · `/news on` · `/remove off` · `/status` · `/stop`",
        "",
        "Send /start again any time to see this list.",
    ])


TOGGLES = {
    "old": ("🕹️ Old Steam games (up to your year)", "notify_old"),
    "remaster": ("♻️ Remakes &amp; remasters", "notify_remaster"),
    "removal": ("🚫 Delisting alerts", "notify_removal"),
}


def menu_message(settings: dict) -> tuple:
    """Текст + inline-кнопки выбора, о чём сообщать."""
    lines = [
        "<b>Welcome!</b> Choose what I should send you:",
        "",
        "Tap a button to switch it on/off:",
    ]
    keyboard = []
    for key, (label, setting) in TOGGLES.items():
        state_on = bool(settings.get(setting, True))
        lines.append(f"· {label}: <b>{'on' if state_on else 'off'}</b>")
        keyboard.append([{"text": f"{label}: {'on' if state_on else 'off'}",
                          "callback_data": f"toggle:{key}"}])
    keyboard.append([{"text": "📋 How to give me your lists", "callback_data": "help"}])
    return "\n".join(lines), keyboard
