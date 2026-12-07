"""Команды Telegram: настройки конкретного человека."""

import logging
import re

from .messages import confirm_message, help_message, status_message

log = logging.getLogger("steambot")

WISHLIST_RE = re.compile(r"store\.steampowered\.com/wishlist/(?:id/)?([A-Za-z0-9_]+)")
VANITY_RE = re.compile(r"steamcommunity\.com/(?:id|profiles)/([A-Za-z0-9_]+)")


def parse_number(text: str, default=None):
    match = re.search(r"\d+", text)
    return int(match.group(0)) if match else default


def parse_on_off(text: str) -> bool:
    return "on" in text.lower() or "yes" in text.lower()


def handle(update: dict, state, bot) -> None:
    """Один присланный человеку ответ бота: команда или файл. Возвращает ответ."""
    message = update.get("message") or update.get("channel_post")
    if not message:
        return None
    chat_id = str(message["chat"]["id"])
    bag = state.bag(chat_id)
    text = (message.get("text") or "").strip()
    document = message.get("document")

    if not text and document:
        raw = bot.file_text(document["file_id"])
        if raw:
            items = parse_csv(raw)
            bag.set_steam_wishlist([appid for appid, _ in items])
            for appid, name in items:
                if str(appid) not in bag.watched():
                    bag.remember_watched(appid, name)
                    bag.push_watch_seed([appid])
            return confirm_message(f"Steam wishlist file read: {len(items)} games")
        return confirm_message("I could not read that file")

    lowered = text.lower()

    if lowered.startswith("/start") or lowered.startswith("/help"):
        return help_message()

    if lowered.startswith("/status"):
        counters = {
            "steam_wl": len(bag.steam_wishlist()),
            "sg_wl": len(bag.sg_wishlist()),
            "library": len(bag.library()),
            "sent": len(bag.sent()),
            "watched": len(bag.watched()),
        }
        return status_message(bag, counters)

    if lowered.startswith("/wishlist"):
        match = WISHLIST_RE.search(text)
        if not match:
            return confirm_message("Send a link like "
                                   "store.steampowered.com/wishlist/id/<your name>")
        slug = match.group(1)
        bag.update_settings({"steam_wishlist_slug": slug, "wl_seeded": False})
        bag.data["wl_seeded"] = False
        return confirm_message(f"Steam wishlist '{slug}' added, I will read it in the next cycle")

    if lowered.startswith("/stopgame"):
        user = text.split(maxsplit=1)[1].strip() if len(text.split(maxsplit=1)) > 1 else ""
        if not user:
            return confirm_message("Use: /stopgame <your stopgame name>")
        bag.update_settings({"stopgame_user": user})
        bag.data["sg_page"] = 1
        bag.data["sg_done"] = False
        return confirm_message(f"stopgame wishlist of '{user}' added")

    if lowered.startswith("/library"):
        match = VANITY_RE.search(text)
        vanity = match.group(1) if match else (text.split(maxsplit=1)[1].strip()
                                               if len(text.split(maxsplit=1)) > 1 else "")
        if not vanity:
            return confirm_message("Send your profile link: steamcommunity.com/id/<name>")
        bag.update_settings({"steam_vanity": vanity})
        bag.set_library([])
        return confirm_message(f"Library of '{vanity}' will be loaded (needs STEAM_API_KEY secret)")

    if lowered.startswith("/years"):
        year = parse_number(text, 2013)
        bag.update_settings({"old_max_year": year})
        return confirm_message(f"Games released up to {year} count as old")

    if lowered.startswith("/keywords"):
        words = [w.strip() for w in text.split(maxsplit=1)[1].split(",")] if len(text.split(maxsplit=1)) > 1 else []
        bag.update_settings({"remaster_keywords": words})
        return confirm_message("Remaster keywords: " + ", ".join(words))

    if lowered.startswith("/price"):
        value = parse_number(text, 0)
        bag.update_settings({"max_price_usd": value or None})
        return confirm_message(f"Max price: ${value}" if value else "Max price: any")

    if lowered.startswith("/free"):
        flag = parse_on_off(text)
        bag.update_settings({"include_free": flag})
        return confirm_message(f"Free games: {'on' if flag else 'off'}")

    if lowered.startswith("/dlc"):
        flag = parse_on_off(text)
        bag.update_settings({"include_dlc": flag})
        return confirm_message(f"DLC: {'on' if flag else 'off'}")

    if lowered.startswith("/news"):
        flag = parse_on_off(text)
        bag.update_settings({"notify_news": flag})
        return confirm_message(f"Delisting news: {'on' if flag else 'off'}")

    if lowered.startswith("/remove"):
        flag = parse_on_off(text)
        bag.update_settings({"notify_removal": flag})
        return confirm_message(f"Delisting alerts: {'on' if flag else 'off'}")

    if lowered.startswith("/stop"):
        state.deactivate(chat_id)
        return "OK, I will not send you messages. Send /start to subscribe again."

    if text:
        return "I did not understand. Send /help for the list of commands."
    return None


def parse_csv(raw: str) -> list:
    """Экспорт вишлиста Steam: колонки game,id."""
    import csv
    import io

    rows = []
    reader = csv.DictReader(io.StringIO(raw))
    for row in reader:
        appid = (row.get("id") or row.get("appid") or "").strip()
        name = (row.get("game") or row.get("name") or "").strip()
        if appid.isdigit():
            rows.append((int(appid), name))
    return rows
