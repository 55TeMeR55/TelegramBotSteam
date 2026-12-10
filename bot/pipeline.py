"""Цикл бота: приём команд, перебор Steam, фильтры каждого пользователя, Telegram."""

import logging
import time

from .commands import handle
from .filters import classify, classify_card, current_year, price_info
from .crypto import decrypt
from .gog import catalog_page as gog_page, normalize as gog_normalize
from .i18n import t
from .messages import (app_message, menu_message, news_message, onboarding_message,
                       removal_message)
from .owned import full_wishlist, owned_games, steam_id, wishlist_ids
from .release import release_year
from .steamapi import clean
from .wishlist import load_csv, stopgame_page

log = logging.getLogger("steambot")

DEFAULT_SOURCES = [{"sort_by": "Name_ASC"}, {"sort_by": "Released_DESC"}]


def merged(cfg: dict, settings: dict) -> dict:
    """Глобальные настройки плюс overrides пользователя."""
    merged = dict(cfg)
    merged.update({k: v for k, v in settings.items() if v is not None})
    return merged


def crawl_round(cfg: dict, state, steam) -> list:
    """Страницы поиска с позициями; возвращает все карточки этого цикла."""
    sources = cfg.get("crawl_sources") or DEFAULT_SOURCES
    pages_left = int(cfg.get("crawl_pages_per_run", 90))
    burst_pages = int(cfg.get("burst_pages", 30))
    burst_pause = float(cfg.get("burst_pause", 35))
    cards = []

    for source in sources:
        sort_by = source["sort_by"]
        entry = state.crawl_entry(sort_by)
        if entry["done"]:
            continue
        while pages_left > 0:
            stopped = False
            for _ in range(min(burst_pages, pages_left)):
                batch = steam.search_cards(entry["pos"], sort_by=sort_by,
                                           filter_type=source.get("filter", "game"))
                if batch is None:
                    stopped = True
                    break
                if not batch:
                    entry["done"] = True
                    break
                cards.extend(batch)
                entry["pos"] += 25
                pages_left -= 1
                time.sleep(steam.sleep)
            if entry["done"] or pages_left <= 0:
                break
            if stopped:
                log.info("Steam оборвал перебор на позиции %d, пауза %d сек",
                         entry["pos"], int(burst_pause))
            time.sleep(burst_pause)
        break  # за цикл двигаем один источник
    return cards


def seed_lists(bag, cfg: dict, steam) -> None:
    """Списки пользователя: вишлист Steam, stopgame, библиотека."""
    user_cfg = merged(cfg, bag.settings())

    csv_path = user_cfg.get("wishlist_csv")
    if csv_path and not bag.data.get("csv_seeded"):
        try:
            items = load_csv(csv_path)
        except OSError as exc:
            log.warning("cannot read wishlist %s: %s", csv_path, exc)
            items = []
        bag.set_steam_wishlist([appid for appid, _ in items])
        for appid, name in items:
            if str(appid) not in bag.watched():
                bag.remember_watched(appid, name)
                bag.push_watch_seed([appid])
        bag.data["csv_seeded"] = True
        log.info("wishlist CSV: %d games", len(items))

    slug = user_cfg.get("steam_wishlist_slug")
    if slug and not bag.data.get("wl_seeded"):
        items = full_wishlist(slug, steam.session)
        bag.set_steam_wishlist([appid for appid, _ in items])
        for appid, name in items:
            if str(appid) not in bag.watched():
                bag.remember_watched(appid, name or str(appid))
                bag.push_watch_seed([appid])
        bag.data["wl_seeded"] = True
        log.info("wishlist %s: %d games", slug, len(items))

    user = user_cfg.get("stopgame_user")
    if user and not bag.data.get("sg_done"):
        page = int(bag.data.get("sg_page", 1))
        names = []
        for _ in range(int(user_cfg.get("sg_pages_per_run", 10))):
            page_names, has_next = stopgame_page(user, page, steam.session)
            if not page_names:
                bag.data["sg_done"] = True
                break
            names.extend(page_names)
            page += 1
            if not has_next:
                bag.data["sg_done"] = True
                break
        bag.data["sg_page"] = page
        if names:
            bag.push_pending_names(names)

    names = bag.pending_names()[: int(user_cfg.get("resolve_per_run", 60))]
    for name in names:
        for item in steam.find_by_name(name)[:1]:
            appid = item["appid"]
            bag.set_sg_wishlist([appid])
            if str(appid) not in bag.watched():
                bag.remember_watched(appid, item.get("title") or name)
                bag.push_watch_seed([appid])
    if names:
        bag.pop_pending_names(len(names))

    vanity = user_cfg.get("steam_vanity")
    secret = cfg.get("bot_encryption_key", "")
    key = decrypt(bag.settings().get("steam_api_key_enc", ""), secret) or cfg.get("steam_api_key")
    if vanity and key:
        steamid = steam_id(vanity, key, steam.session)
        if steamid:
            if not bag.library():
                owned = owned_games(steamid, key, steam.session)
                bag.set_library(owned)
                log.info("library %s: %d games", vanity, len(owned))
            wish = wishlist_ids(steamid, key, steam.session)
            if wish:
                bag.set_steam_wishlist(wish)
                log.info("wishlist %s via API: %d games", vanity, len(wish))

    for appid in bag.watch_seed()[: int(user_cfg.get("seed_news_per_run", 100))]:
        for news in steam.get_news(appid):
            bag.add_news(appid, news["guid"])
        bag.pop_watch_seed(appid)


def gog_sync(state, steam, cfg: dict) -> None:
    """Порции каталога GOG в общий кэш названий (для значка «есть и в GOG»)."""
    if state.gog_done():
        return
    pages = int(cfg.get("gog_pages_per_run", 5))
    offset = state.gog_offset()
    fetched = 0
    for _ in range(pages):
        titles, total = gog_page(steam.session, offset)
        if not titles:
            state.set_gog_done(True)
            break
        state.gog_add(gog_normalize(name) for name in titles)
        offset += len(titles)
        fetched += len(titles)
        if total and offset >= total:
            state.set_gog_done(True)
            break
    state.set_gog_offset(offset)
    if fetched:
        log.info("GOG catalog: +%d titles (offset %d, done %s)",
                 fetched, offset, state.gog_done())


def localize_ru(hits: list, steam, budget: int) -> None:
    """Для русских пользователей: жанры и описание из русской версии Steam.

    Если русской версии нет, описание остаётся английским и добавляется пометка.
    """
    appids = [h["appid"] for h in hits][:budget]
    if not appids:
        return
    ru_details = steam.get_localized(appids, "russian")
    by_appid = {h["appid"]: h for h in hits}
    for appid, data in ru_details.items():
        info = by_appid.get(appid)
        if not info:
            continue
        genres = [g if isinstance(g, str) else (g.get("description") or "")
                  for g in data.get("genres") or []]
        genres = [g for g in genres if g]
        if genres:
            info["genres"] = genres
        blurb = clean(data.get("short_description") or data.get("about_the_game") or "")
        if blurb:
            info["blurb"] = blurb[:280]
            info["blurb_note"] = False
        else:
            info["blurb_note"] = True
    # игр без русской версии описание остаётся английским — помечаем
    for info in hits:
        if info["appid"] not in ru_details and info.get("blurb"):
            info["blurb_note"] = True


def annotate(hits: list, bag, steam, today_year: int, budget: int, lang: str = "en",
             gog_titles: set | None = None) -> list:
    """Пометки списков и год оригинального релиза из Википедии."""
    steam_wl = bag.steam_wishlist()
    sg_wl = bag.sg_wishlist()
    library = bag.library()

    for info in hits:
        appid = info["appid"]
        badges = []
        if appid in steam_wl:
            badges.append(t(lang, "badge_steam"))
        if appid in library:
            badges.append(t(lang, "badge_library"))
        if appid in sg_wl:
            badges.append(t(lang, "badge_sg"))
        if gog_titles and gog_normalize(info["name"]) in gog_titles:
            badges.append(t(lang, "badge_gog"))
        info["badges"] = badges

        if budget > 0 and info.get("year") is not None:
            year, title = release_year(info["name"], steam.session, today_year)
            if year:
                info["original_year"] = year
            budget -= 1
    return hits


def send_hits(hits: list, bag, cfg: dict, notifier, chat_id, dry_run: bool,
              lang: str = "en", steam_session=None, currencies: list | None = None) -> int:
    """Сообщаем только о новых играх, старые — первыми."""
    fresh = [h for h in hits if h["appid"] not in bag.sent()]
    ordered = sorted(fresh, key=lambda h: (h.get("year") or 9999, h["appid"]))
    limit = int(cfg.get("max_messages_per_run", 60))
    sent = 0

    if dry_run:
        for info in ordered[:limit]:
            log.info("[dry-run] %s",
                     app_message(info, lang, steam_session, currencies).replace("\n", " | "))
        return 0

    for index, info in enumerate(ordered):
        if sent >= limit:
            bag.push_pending([h["appid"] for h in ordered[index:]])
            break
        message_id = notifier.send(chat_id,
                                   app_message(info, lang, steam_session, currencies),
                                   photo_url=info.get("header_image"))
        if message_id:
            bag.mark_seen([info["appid"]])
            bag.mark_sent([info["appid"]])
            bag.pop_pending(info["appid"])
            bag.remember_msg(message_id)
            bag.remember_sent_name(info["name"])
            sent += 1
        else:
            bag.push_pending([info["appid"]])
    return sent


def clear_chat(bag, notifier, chat_id, cap: int) -> int:
    """Удаляю свои сообщения из чата, по ~40 за цикл."""
    queue = bag.data.get("clear_cursor", [])
    if not queue:
        return 0
    deleted = 0
    for message_id in queue[:cap]:
        if notifier.delete_message(chat_id, message_id):
            deleted += 1
    bag.data["clear_cursor"] = queue[cap:]
    if not bag.data["clear_cursor"]:
        bag.clear_msg_ids()
        log.info("chat %s cleared: %d messages deleted", chat_id, deleted)
    return 0


def sync_watched(bag, cfg: dict, steam, notifier, chat_id, dry_run: bool, budget: int,
                lang: str = "en") -> int:
    """Слежение за списком пользователя: исчезновение из продажи и новости об этом."""
    watched = sorted(int(a) for a in bag.watched())
    if not watched:
        return 0

    per_run = int(cfg.get("watch_check_per_run", 150))
    cursor = bag.watch_cursor() % len(watched)
    batch = watched[cursor:cursor + per_run]
    if cursor + per_run > len(watched):
        batch += watched[:(cursor + per_run) % len(watched)]
    bag.set_watch_cursor((cursor + per_run) % len(watched))

    names = bag.watched()
    details = steam.get_app_details(batch)
    removal_words = cfg.get("removal_keywords", [])
    sent = 0

    for appid in batch:
        if sent >= budget:
            break
        name = names.get(str(appid)) or str(appid)
        data = details.get(appid)
        old_price, old_discount = bag.last_price(appid)

        if data is None:
            if cfg.get("notify_removal", True) and old_price is not None:
                if dry_run:
                    log.info("[dry-run] %s: the Steam page is gone", name)
                    sent += 1
                    continue
                if notifier.send(chat_id, removal_message(name, appid, "card", lang)):
                    sent += 1
            continue

        price, discount = price_info(data)
        # ценник пропал, игра не бесплатная — сняли с продажи
        if cfg.get("notify_removal", True) and old_price is not None \
                and price is None and not data.get("is_free"):
            if dry_run:
                log.info("[dry-run] %s: price gone (was %s)", name, old_price)
                sent += 1
                continue
            if notifier.send(chat_id, removal_message(name, appid, "price", lang)):
                sent += 1

        bag.set_price(appid, price, discount)

        if not cfg.get("notify_news", True):
            continue
        seen_news = bag.news_seen(appid)
        for item in steam.get_news(appid):
            if sent >= budget:
                break
            if item["guid"] in seen_news:
                continue
            lowered = item["title"].lower()
            if not any(word.lower() in lowered for word in removal_words):
                bag.add_news(appid, item["guid"])
                continue
            if dry_run:
                log.info("[dry-run] delisting %s: %s", name, item["title"])
                sent += 1
                continue
            if notifier.send(chat_id, news_message(name, item, lang)):
                bag.add_news(appid, item["guid"])
                sent += 1
    return sent


def run_cycle(cfg: dict, state, steam, notifier, dry_run: bool = False) -> dict:
    today_year = current_year()
    limit = int(cfg.get("max_messages_per_run", 60))
    summary = {"cards": 0, "checked": 0, "hits": 0, "sent": 0, "users": 0}

    # 1. команды пользователей
    if not dry_run:
        updates, offset = notifier.get_updates(state.update_offset())
        for update in updates:
            reply = handle(update, state, notifier, cfg)
            if isinstance(reply, str):
                chat_id = str((update.get("message") or {}).get("chat", {}).get("id", ""))
                if chat_id:
                    notifier.send(chat_id, reply)
            elif reply:
                notifier.send(reply["chat_id"], reply["text"],
                              reply_markup=reply.get("keyboard"))
        if updates:
            state.set_update_offset(offset)
        # владелец репозитория подписывается автоматически, настройки из config.json
        owner = cfg.get("telegram_chat_id")
        if owner:
            state.migrate(owner)
            bag = state.bag(owner)
            if not bag.settings():
                bag.update_settings({key: cfg[key] for key in
                                     ("old_max_year", "remaster_keywords", "remake_tag_ids",
                                      "blacklist_keywords", "interest_genres", "exclude_genres",
                                      "include_free", "include_dlc", "steam_vanity",
                                      "steam_wishlist_slug", "stopgame_user", "wishlist_csv",
                                      "removal_keywords") if cfg.get(key)})

    bags = state.bags()
    summary["users"] = len(bags)

    # 2. общий перебор каталога
    cards = crawl_round(cfg, state, steam)
    summary["cards"] = len(cards)

    # 2b. каталог GOG порциями (значок «есть и в GOG»)
    if not dry_run:
        gog_sync(state, steam, cfg)

    # 3. кандидатов по всем пользователям проверяем один раз
    candidate_ids = set()
    per_user = {}
    for chat_id, bag in bags.items():
        user_cfg = merged(cfg, bag.settings())
        if not dry_run and not bag.data.get("onboarded"):
            menu_text, keyboard = menu_message(bag.settings())
            notifier.send(chat_id, menu_text, reply_markup=keyboard)
            bag.data["onboarded"] = True
        seen = bag.seen()
        hits_ids = {card["appid"] for card in cards
                    if card["appid"] not in seen and classify_card(card, user_cfg, today_year)}
        per_user[chat_id] = hits_ids
        candidate_ids.update(hits_ids)

    batch = list(candidate_ids)[: int(cfg.get("verify_per_run", 120))]
    details = steam.get_app_details(batch)
    summary["checked"] = len(batch)
    tags_by_appid = {card["appid"]: card.get("tag_ids") for card in cards}

    # 4. сообщения каждому
    gog_titles = state.gog_titles() if not dry_run else set()
    for chat_id, bag in bags.items():
        user_cfg = merged(cfg, bag.settings())
        lang = bag.settings().get("lang", "en")
        hits = []
        for appid in per_user[chat_id]:
            if appid not in details:
                continue
            info = classify(appid, details[appid], user_cfg, today_year, tags_by_appid.get(appid))
            if info:
                hits.append(info)
        if lang == "ru" and hits and not dry_run:
            localize_ru(hits, steam, int(user_cfg.get("ru_localize_per_run", 30)))
        annotate(hits, bag, steam, today_year, int(user_cfg.get("wiki_per_run", 40)), lang,
                 gog_titles)
        currencies = bag.settings().get("currencies") or None
        sent = send_hits(hits, bag, user_cfg, notifier, chat_id, dry_run, lang,
                         steam.session, currencies)
        summary["sent"] += sent
        summary["hits"] += len(hits)

        if not dry_run:
            seed_lists(bag, cfg, steam)
            summary["sent"] += sync_watched(bag, user_cfg, steam, notifier, chat_id,
                                            dry_run, max(0, limit - sent), lang)
            summary["sent"] += clear_chat(bag, notifier, chat_id, int(user_cfg.get("delete_per_run", 40)))
            hit_ids = {h["appid"] for h in hits}
            pending = set(bag.pending())
            bag.mark_seen([a for a in (c["appid"] for c in cards)
                           if a not in hit_ids and a not in pending])

    if not dry_run:
        if state.all_crawls_done():
            state.finish_round()
        state.inc_sent(summary["sent"])
        state.mark_run()
        state.save()

    progress = {key: entry["pos"] for key, entry in state.data.get("crawls", {}).items()}
    log.info("cards %d, checked %d, hits %d, sent %d, users %d, positions %s, rounds %d",
             summary["cards"], summary["checked"], summary["hits"], summary["sent"],
             summary["users"], progress, int(state.data.get("crawl_rounds", 0)))
    return summary
