"""Сборка текстов сообщений для Telegram."""

import html

from .steamapi import clean

KIND_LABEL = {
    "old": "🕹️ Старая игра — впервые в Steam",
    "remaster": "♻️ Ремастер / ремейк старой игры",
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
            lines.append(f"📅 В Steam: {info['year']} г. ({info['age_years']} лет назад)")
        else:
            lines.append(f"📅 В Steam: {info['year']} г.")
    elif info.get("released_str"):
        lines.append(f"📅 {html.escape(clean(info['released_str']))}")

    if info.get("original_year"):
        lines.append(f"🌐 Оригинальный релиз: {info['original_year']} г.")

    tags = info.get("steam_tags")
    if tags:
        lines.append("🏷 " + ", ".join(tags))

    if info.get("genres"):
        lines.append("🎭 " + ", ".join(info["genres"][:6]))

    if info.get("is_free"):
        lines.append("💰 Free to play")
    elif info.get("price_usd") is not None:
        if info.get("discount_percent"):
            lines.append(f"💰 {info['price_usd']:.2f} $ (скидка {info['discount_percent']}%)")
        else:
            lines.append(f"💰 {info['price_usd']:.2f} $")

    if info.get("developer"):
        lines.append("👷 " + html.escape(clean(info["developer"])))

    if info.get("publisher"):
        lines.append("🏤 Издатель: " + html.escape(clean(info["publisher"])))

    blurb = info.get("blurb")
    if blurb:
        lines.append("📝 " + html.escape(blurb))

    lines.append(f"🔗 {app_url(info['appid'])}")
    return "\n".join(lines)


def news_message(name: str, item: dict) -> str:
    lines = [
        f"🔔 <b>{html.escape(name)}</b> — новость в Steam",
        html.escape(item["title"]),
    ]
    if item.get("date"):
        lines.append("📅 " + html.escape(item["date"]))
    lines.append(f"🔗 {item['link']}")
    return "\n".join(lines)


def price_message(name: str, appid: int, old_price, new_price, discount: int) -> str:
    lines = [f"💸 <b>{html.escape(name)}</b> — цена в Steam изменилась"]
    if old_price is not None and new_price is not None and new_price < old_price:
        lines.append(f"было {old_price:.2f} $ → стало {new_price:.2f} $")
    if discount:
        lines.append(f"🔥 скидка {discount}%")
    lines.append(f"🔗 {app_url(appid)}")
    return "\n".join(lines)


def removal_message(name: str, appid: int, reason: str) -> str:
    """Игра из списка желаемого исчезла из продажи."""
    if reason == "card":
        lines = [f"🚫 <b>{html.escape(name)}</b> — карточка исчезла из Steam",
                 "игру сняли с продажи или скрыли из стора"]
    else:
        lines = [f"🚫 <b>{html.escape(name)}</b> — игра больше не продаётся",
                 "ценник с карточки пропал"]
    lines.append(f"🔗 {app_url(appid)}")
    return "\n".join(lines)
