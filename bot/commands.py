"""Команды Telegram: настройки конкретного человека, язык ответов."""

import csv
import io
import logging
import re

from .crypto import encrypt
from .i18n import CURRENCIES, DEFAULT_CURRENCIES, t
from .messages import (confirm_message, help_message, menu_message, onboarding_message,
                       status_message, TOGGLES)

log = logging.getLogger("steambot")

WISHLIST_RE = re.compile(r"store\.steampowered\.com/wishlist/(?:id/)?([A-Za-z0-9_]+)")
VANITY_RE = re.compile(r"steamcommunity\.com/(?:id|profiles)/([A-Za-z0-9_]+)")
STOPGAME_RE = re.compile(r"stopgame\.ru/user/([A-Za-z0-9_-]+)")

STRINGS = {
    "file_no_list": ("В файле нет списка игр. Пришлите экспорт вишлиста Steam "
                     "(колонки game,id)",
                     "The file has no game list. Send the Steam wishlist export "
                     "(columns: game,id)"),
    "file_read": ("Вишлист Steam прочитан: {n} игр",
                  "Steam wishlist read: {n} games"),
    "file_unread": ("Я не смог прочитать этот файл", "I could not read that file"),
    "wishlist_help": ("Пришлите ссылку вида store.steampowered.com/wishlist/id/<ваш ник> "
                      "или файл экспорта вишлиста",
                      "Send a link like store.steampowered.com/wishlist/id/<your name>, "
                      "or attach the wishlist export file"),
    "wishlist_added": ("Вишлист Steam «{slug}» добавлен, прочитаю в следующем цикле",
                       "Steam wishlist '{slug}' added, I read it in the next cycle"),
    "csv_help": ("Прикрепите файл экспорта вишлиста (Steam → Список желаемого → "
                 "«Экспортировать список желаемого»), я его прочитаю",
                 "Attach the wishlist export file (Steam → Wishlist → Export wishlist) "
                 "and I will read it"),
    "stopgame_help": ("Пришлите ссылку на ваш вишлист, например "
                      "stopgame.ru/user/<name>/games/wishlist",
                      "Send your stopgame wishlist link, e.g. "
                      "stopgame.ru/user/<name>/games/wishlist"),
    "stopgame_added": ("Вишлист stopgame «{user}» добавлен",
                       "stopgame wishlist of '{user}' added"),
    "library_help": ("Пришлите ссылку профиля: steamcommunity.com/id/<ник>",
                     "Send your profile link: steamcommunity.com/id/<name>"),
    "library_key": ("Профиль «{vanity}» добавлен. Для отметок «в библиотеке» пришлите "
                    "/key <ваш Steam web API key> (Steam → Account → Developer → My API Key)",
                    "Profile '{vanity}' added. To read your library send "
                    "/key <your Steam web API key> (Steam → Account → Developer → My API Key)"),
    "library_next": ("Библиотека «{vanity}» будет загружена в следующем цикле",
                     "Library of '{vanity}' will be loaded in the next cycle"),
    "key_bad": ("Это не похоже на ключ Steam Web API (32 hex символа)",
                "That does not look like a Steam web API key (32 hex chars)"),
    "key_no_secret": ("У бота нет ключа шифрования (секрет BOT_ENCRYPTION_KEY), "
                      "я не могу сохранить ваш ключ безопасно",
                      "The bot has no encryption key (secret BOT_ENCRYPTION_KEY), "
                      "so I cannot store your key safely"),
    "key_stored": ("Ключ API сохранён в шифровании. Библиотека и вишлист будут читаться "
                   "через Steam API в следующем цикле",
                   "API key stored encrypted. Library and wishlist will be read through "
                   "the Steam API in the next cycle"),
    "years_set": ("Старыми играми считаю релизы до {year} года",
                  "Games released up to {year} count as legacy"),
    "keywords_set": ("Слова-маркеры ремастеров: {words}", "Remaster keywords: {words}"),
    "price_set": ("Максимальная цена: ${value}", "Max price: ${value}"),
    "price_any": ("Максимальная цена: любая", "Max price: any"),
    "free_set": ("Бесплатные игры: {flag}", "Free games: {flag}"),
    "dlc_set": ("DLC: {flag}", "DLC: {flag}"),
    "news_set": ("Новости о снятии: {flag}", "Delisting news: {flag}"),
    "remove_set": ("Уведомления о снятии: {flag}", "Delisting alerts: {flag}"),
    "lang_set": ("Пишу по-русски", "Writing in English"),
    "sent_none": ("Я вам ещё ничего не присылал", "I have not sent you games yet"),
    "sent_list": ("<b>Последние отправленные игры</b>", "The last games I sent"),
    "reset_count": ("Список отправленного обнулён: {n} игр. Они придут снова.",
                    "Sent list cleared: {n} games. They will come again."),
    "clear_started": ("Удаляю свои сообщения из этого чата: {n} шт., "
                      "это займёт пару минут",
                      "Deleting my messages from this chat: {n}, it takes a couple of minutes"),
    "clear_none": ("Мои сообщения в этом чате не найдены",
                   "I have no messages stored in this chat"),
    "stop_text": ("Хорошо, присылать не буду. Отправьте /start, чтобы снова подписаться.",
                  "OK, I will not send you messages. Send /start to subscribe again."),
    "currency_set": ("Валюты: {value}", "Currencies: {value}"),
    "currency_bad": ("Неизвестный код валюты. Доступны: {value}",
                     "Unknown currency code. Available: {value}"),
    "unknown": ("Не понял. Отправьте /start — список команд.",
                "I did not understand. Send /start for the list of commands."),
}


def s(lang: str, key: str) -> str:
    ru, en = STRINGS[key]
    return ru if lang == "ru" else en


def parse_number(text: str, default=None):
    match = re.search(r"\d+", text)
    return int(match.group(0)) if match else default


def parse_on_off(text: str) -> bool:
    lowered = text.lower()
    return "on" in lowered or "yes" in lowered or "вкл" in lowered


def parse_csv(raw: str) -> list:
    """Экспорт вишлиста Steam: колонки game,id."""
    rows = []
    reader = csv.DictReader(io.StringIO(raw))
    for row in reader:
        appid = (row.get("id") or row.get("appid") or "").strip()
        name = (row.get("game") or row.get("name") or "").strip()
        if appid.isdigit():
            rows.append((int(appid), name))
    return rows


def handle(update: dict, state, bot, cfg: dict):
    """Команда, файл или нажатие кнопки. Возвращает dict chat_id + text."""
    callback = update.get("callback_query")
    if callback:
        chat_id = str(callback["message"]["chat"]["id"])
        bag = state.bag(chat_id)
        data = callback.get("data", "")
        bot.answer_callback(callback["id"], "OK")
        if data.startswith("toggle:"):
            key = data.split(":", 1)[1]
            entry = TOGGLES.get(key)
            if entry:
                setting = entry[4]
                flag = not bool(bag.settings().get(setting, True))
                bag.update_settings({setting: flag})
            text, keyboard = menu_message(bag.settings())
            return {"chat_id": chat_id, "text": text, "keyboard": keyboard}
        if data.startswith("lang:"):
            lang = data.split(":", 1)[1]
            bag.update_settings({"lang": lang})
            text, keyboard = menu_message(bag.settings())
            return {"chat_id": chat_id, "text": text, "keyboard": keyboard}
        if data.startswith("cur:"):
            code = data.split(":", 1)[1]
            from .i18n import CURRENCIES, DEFAULT_CURRENCIES
            lang = bag.settings().get("lang", "en")
            codes = list(bag.settings().get("currencies")
                         or DEFAULT_CURRENCIES.get(lang, ["usd"]))
            if code in CURRENCIES:
                if code in codes:
                    if len(codes) > 1:
                        codes.remove(code)
                else:
                    codes.append(code)
                bag.update_settings({"currencies": codes})
            text, keyboard = menu_message(bag.settings())
            return {"chat_id": chat_id, "text": text, "keyboard": keyboard}
        if data == "help":
            lang = bag.settings().get("lang", "en")
            return {"chat_id": chat_id, "text": onboarding_message(lang)}
        return None

    message = update.get("message") or update.get("channel_post")
    if not message:
        return None
    chat_id = str(message["chat"]["id"])
    bag = state.bag(chat_id)
    lang = bag.settings().get("lang", "en")
    text = (message.get("text") or "").strip()
    document = message.get("document")
    secret_key = cfg.get("bot_encryption_key", "")

    def reply(body: str) -> dict:
        return {"chat_id": chat_id, "text": confirm_message(body, lang)}

    if not text and document:
        raw = bot.file_text(document["file_id"])
        if raw:
            items = parse_csv(raw)
            if not items:
                return reply(s(lang, "file_no_list"))
            bag.set_steam_wishlist([appid for appid, _ in items])
            for appid, name in items:
                if str(appid) not in bag.watched():
                    bag.remember_watched(appid, name)
                    bag.push_watch_seed([appid])
            return reply(s(lang, "file_read").format(n=len(items)))
        return reply(s(lang, "file_unread"))

    lowered = text.lower()

    if lowered.startswith("/start"):
        bag.data["onboarded"] = True
        menu_text, keyboard = menu_message(bag.settings())
        return {"chat_id": chat_id, "text": menu_text, "keyboard": keyboard}

    if lowered.startswith("/help"):
        return {"chat_id": chat_id, "text": help_message(lang)}

    if lowered.startswith("/status"):
        counters = {
            "steam_wl": len(bag.steam_wishlist()),
            "sg_wl": len(bag.sg_wishlist()),
            "library": len(bag.library()),
            "sent": len(bag.sent()),
            "watched": len(bag.watched()),
        }
        return {"chat_id": chat_id, "text": status_message(bag, counters, lang)}

    if lowered.startswith("/lang"):
        rest = lowered.split(maxsplit=1)[1] if len(lowered.split(maxsplit=1)) > 1 else ""
        lang = "ru" if "ru" in rest else "en" if "en" in rest else "ru"
        bag.update_settings({"lang": lang})
        return reply(s(lang, "lang_set"))

    if lowered.startswith("/currency"):
        from .i18n import CURRENCIES, currency_names
        rest = lowered.split(maxsplit=1)[1] if len(lowered.split(maxsplit=1)) > 1 else ""
        codes = [c.strip() for c in rest.replace(";", ",").split(",") if c.strip()]
        bad = [c for c in codes if c not in CURRENCIES]
        if bad:
            return reply(s(lang, "currency_bad").format(
                value=", ".join(sorted(CURRENCIES))))
        if not codes:
            return reply(s(lang, "currency_bad").format(
                value=", ".join(sorted(CURRENCIES))))
        bag.update_settings({"currencies": codes})
        return reply(s(lang, "currency_set").format(value=currency_names(codes, lang)))

    if lowered.startswith("/sent"):
        names = bag.sent_names_list()
        if not names:
            return {"chat_id": chat_id, "text": confirm_message(s(lang, "sent_none"), lang)}
        lines = [confirm_message(s(lang, "sent_list"), lang)] + [html_escape(n) for n in names]
        return {"chat_id": chat_id, "text": "\n".join(lines)}

    if lowered.startswith("/reset"):
        count = bag.reset_sent()
        return reply(s(lang, "reset_count").format(n=count))

    if lowered.startswith("/clear"):
        ids = bag.msg_ids()
        if not ids:
            return reply(s(lang, "clear_none"))
        bag.data["clear_cursor"] = list(ids)
        return reply(s(lang, "clear_started").format(n=len(ids)))

    if lowered.startswith("/wishlist"):
        match = WISHLIST_RE.search(text)
        if not match:
            return reply(s(lang, "wishlist_help"))
        slug = match.group(1)
        bag.update_settings({"steam_wishlist_slug": slug})
        bag.data["wl_seeded"] = False
        return reply(s(lang, "wishlist_added").format(slug=slug))

    if lowered.startswith("/csv"):
        return reply(s(lang, "csv_help"))

    if lowered.startswith("/stopgame"):
        rest = text.split(maxsplit=1)[1].strip() if len(text.split(maxsplit=1)) > 1 else ""
        match = STOPGAME_RE.search(rest)
        user = match.group(1) if match else rest
        if not user:
            return reply(s(lang, "stopgame_help"))
        bag.update_settings({"stopgame_user": user})
        bag.data["sg_page"] = 1
        bag.data["sg_done"] = False
        return reply(s(lang, "stopgame_added").format(user=user))

    if lowered.startswith("/library"):
        match = VANITY_RE.search(text)
        vanity = match.group(1) if match else (text.split(maxsplit=1)[1].strip()
                                               if len(text.split(maxsplit=1)) > 1 else "")
        if not vanity:
            return reply(s(lang, "library_help"))
        bag.update_settings({"steam_vanity": vanity})
        if not bag.settings().get("steam_api_key_enc"):
            return reply(s(lang, "library_key").format(vanity=vanity))
        return reply(s(lang, "library_next").format(vanity=vanity))

    if lowered.startswith("/key"):
        key = text.split(maxsplit=1)[1].strip() if len(text.split(maxsplit=1)) > 1 else ""
        if len(key) < 26:
            return reply(s(lang, "key_bad"))
        if not secret_key:
            return reply(s(lang, "key_no_secret"))
        bag.update_settings({"steam_api_key_enc": encrypt(key, secret_key)})
        return reply(s(lang, "key_stored"))

    if lowered.startswith("/years"):
        year = parse_number(text, 2013)
        bag.update_settings({"old_max_year": year})
        return reply(s(lang, "years_set").format(year=year))

    if lowered.startswith("/keywords"):
        words = [w.strip() for w in text.split(maxsplit=1)[1].split(",")] \
            if len(text.split(maxsplit=1)) > 1 else []
        bag.update_settings({"remaster_keywords": words})
        return reply(s(lang, "keywords_set").format(words=", ".join(words)))

    if lowered.startswith("/price"):
        value = parse_number(text, 0)
        bag.update_settings({"max_price_usd": value or None})
        return reply(s(lang, "price_set").format(value=value) if value
                     else s(lang, "price_any"))

    if lowered.startswith("/free"):
        flag = parse_on_off(text)
        bag.update_settings({"include_free": flag})
        return reply(s(lang, "free_set").format(flag=t(lang, "on") if flag else t(lang, "off")))

    if lowered.startswith("/dlc"):
        flag = parse_on_off(text)
        bag.update_settings({"include_dlc": flag})
        return reply(s(lang, "dlc_set").format(flag=t(lang, "on") if flag else t(lang, "off")))

    if lowered.startswith("/news"):
        flag = parse_on_off(text)
        bag.update_settings({"notify_news": flag})
        return reply(s(lang, "news_set").format(flag=t(lang, "on") if flag else t(lang, "off")))

    if lowered.startswith("/remove"):
        flag = parse_on_off(text)
        bag.update_settings({"notify_removal": flag})
        return reply(s(lang, "remove_set").format(flag=t(lang, "on") if flag
                                                  else t(lang, "off")))

    if lowered.startswith("/stop"):
        state.deactivate(chat_id)
        return {"chat_id": chat_id, "text": s(lang, "stop_text")}

    if text:
        return {"chat_id": chat_id, "text": s(lang, "unknown")}
    return None


def html_escape(value: str) -> str:
    import html
    return html.escape(value)
