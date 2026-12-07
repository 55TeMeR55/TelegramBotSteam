"""Один цикл бота: перебор Steam-стора -> карточки игр, слежение за списком, исчезновение из продажи."""

import logging
import time

from .filters import classify, classify_card, current_year, price_info
from .messages import app_message, news_message, price_message, removal_message
from .owned import full_wishlist, owned_games, steam_id
from .release import release_year
from .wishlist import load_csv, stopgame_page

log = logging.getLogger("steambot")

DEFAULT_SOURCES = [{"sort_by": "Name_ASC"}, {"sort_by": "Released_DESC"}]


def crawl_round(cfg: dict, state, steam, today_year: int) -> tuple:
    """Перебор страниц поиска с сохранёнными позициями по каждому сортировщику.

    Name_ASC проходит весь каталог Steam по алфавиту — только так видны игры,
    выпущенные до 2014 года. Released_DESC даёт свежие релизы, где сидят
    ремастеры и ремейки.
    Возвращает (кандидаты, все просмотренные appid, все ли источники кончились).
    """
    sources = cfg.get("crawl_sources") or DEFAULT_SOURCES
    pages_left = int(cfg.get("crawl_pages_per_run", 120))
    burst_pages = int(cfg.get("burst_pages", 30))
    burst_pause = float(cfg.get("burst_pause", 35))
    cards = []
    all_done = True

    for source in sources:
        sort_by = source["sort_by"]
        entry = state.crawl_entry(sort_by)
        if entry["done"]:
            continue
        all_done = False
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
            # Steam обрывает перебор после ~30 страниц подряд, пауза его открывает
            if stopped:
                log.info("Steam оборвал перебор на позиции %d, пауза %d сек",
                         entry["pos"], int(burst_pause))
            time.sleep(burst_pause)
        break  # за цикл двигаем один источник, позиции идут ровно

    seen = state.seen()
    pending = set(state.pending())
    candidates = []
    for card in cards:
        appid = card["appid"]
        if appid in seen and appid not in pending:
            continue
        if classify_card(card, cfg, today_year):
            candidates.append(card)
    return candidates, [card["appid"] for card in cards], all_done


def verify(candidates: list, cfg: dict, steam, today_year: int) -> list:
    """Кандидатов проверяем по настоящей карточке игры (тип, жанры, цена)."""
    limit = int(cfg.get("verify_per_run", 200))
    batch = candidates[:limit]
    details = steam.get_app_details([card["appid"] for card in batch])
    hits = []
    for card in batch:
        info = classify(card["appid"], details.get(card["appid"]), cfg, today_year,
                       card.get("tag_ids"))
        if info:
            hits.append(info)
    return hits


def annotate(hits: list, cfg: dict, state, steam, today_year: int) -> list:
    """Пометки: вишлист Steam, библиотека, вишлист stopgame, год из Википедии."""
    steam_wl = state.steam_wishlist()
    sg_wl = state.sg_wishlist()
    library = state.library()
    wiki_budget = int(cfg.get("wiki_per_run", 40))

    for info in hits:
        appid = info["appid"]
        badges = []
        if appid in steam_wl:
            badges.append("💜 в вишлисте Steam")
        if appid in library:
            badges.append("✔ уже в библиотеке")
        if appid in sg_wl:
            badges.append("🔶 в вишлисте stopgame")
        info["badges"] = badges

        if wiki_budget > 0 and info.get("year") is not None:
            year, title = release_year(info["name"], steam.session, today_year)
            if year:
                info["original_year"] = year
                info["wiki_title"] = title
            wiki_budget -= 1
    return hits


def send_app_hits(hits: list, cfg: dict, state, notifier, dry_run: bool) -> int:
    """Самые старые игры — в начале. Повторы не отправляем, очередь не теряем."""
    already = state.sent()
    fresh = [h for h in hits if h["appid"] not in already]
    ordered = sorted(fresh, key=lambda h: (h.get("year") or 9999, h["appid"]))
    limit = int(cfg.get("max_messages_per_run", 60))
    sent = 0

    if dry_run:
        for info in ordered[:limit]:
            log.info("[dry-run] %s", app_message(info).replace("\n", " | "))
        return 0

    for index, info in enumerate(ordered):
        if sent >= limit:
            state.push_pending([h["appid"] for h in ordered[index:]])
            break
        if notifier.send(app_message(info), photo_url=info.get("header_image")):
            state.mark_seen([info["appid"]])
            state.mark_sent([info["appid"]])
            state.pop_pending(info["appid"])
            state.inc_sent()
            sent += 1
        else:
            state.push_pending([info["appid"]])
    return sent


def seed_watchlist(cfg: dict, state, steam) -> None:
    """Заполняем список слежения: CSV вишлиста Steam и вишлист stopgame."""
    csv_path = cfg.get("wishlist_csv")
    if csv_path and not state.steam_wishlist():
        try:
            items = load_csv(csv_path)
        except OSError as exc:
            log.warning("не могу прочитать вишлист %s: %s", csv_path, exc)
            items = []
        for appid, name in items:
            state.set_steam_wishlist([appid])
            if str(appid) not in state.watched():
                state.remember_watched(appid, name)
                state.push_watch_seed([appid])
        state.data["csv_seeded"] = True
        log.info("вишлист Steam из CSV: %d игр", len(items))

    # публичный вишлист Steam перечитываем целиком один раз
    slug = cfg.get("steam_wishlist_slug")
    if slug and not state.data.get("wl_seeded"):
        items = full_wishlist(slug, steam.session)
        for appid, name in items:
            state.set_steam_wishlist([appid])
            if str(appid) not in state.watched():
                state.remember_watched(appid, name or str(appid))
                state.push_watch_seed([appid])
        state.data["wl_seeded"] = True
        log.info("вишлист Steam (%s): %d игр", slug, len(items))

    # библиотека: steamid из ника профиля, потом owned games
    key = cfg.get("steam_api_key")
    vanity = cfg.get("steam_vanity")
    if key and vanity and not state.library():
        steamid = steam_id(vanity, key, steam.session)
        if steamid:
            owned = owned_games(steamid, key, steam.session)
            state.set_library(owned)
            state.data["library_steamid"] = steamid
            log.info("библиотека Steam: %d игр", len(owned))

    user = cfg.get("stopgame_user")
    if user and not state.data.get("sg_done"):
        page = int(state.data.get("sg_page", 1))
        names = []
        for _ in range(int(cfg.get("sg_pages_per_run", 10))):
            page_names, has_next = stopgame_page(user, page, steam.session)
            if not page_names:
                state.data["sg_done"] = True
                break
            names.extend(page_names)
            page += 1
            if not has_next:
                state.data["sg_done"] = True
                break
        state.data["sg_page"] = page
        if names:
            state.push_pending_names(names)

    # имена из stopgame переводим в appid через поиск стора
    names = state.pending_names()[: int(cfg.get("resolve_per_run", 60))]
    for name in names:
        for item in steam.find_by_name(name)[:1]:
            appid = item["appid"]
            state.set_sg_wishlist([appid])
            if str(appid) not in state.watched():
                state.remember_watched(appid, item.get("title") or name)
                state.push_watch_seed([appid])
    if names:
        state.pop_pending_names(len(names))

    # архив новостей помечаем прочитанным, чтобы не вывалить всё сразу
    for appid in state.watch_seed()[: int(cfg.get("seed_news_per_run", 100))]:
        for news in steam.get_news(appid):
            state.add_news(appid, news["guid"])
        state.pop_watch_seed(appid)

    for appid in [int(a) for a in cfg.get("watched_appids", [])]:
        if str(appid) not in state.watched():
            state.remember_watched(appid, str(appid))
            state.push_watch_seed([appid])


def is_removal_news(title: str, keywords: list) -> bool:
    lowered = title.lower()
    return any(word.lower() in lowered for word in keywords)


def sync_watched(cfg: dict, state, steam, notifier, dry_run: bool, budget: int) -> int:
    """Слежение за списком: исчезновение из продажи и новости о снятии с продажи.

    Игры перебираем по кругу, за цикл — watch_check_per_run игр.
    """
    watched = sorted(int(a) for a in state.watched())
    if not watched:
        return 0

    per_run = int(cfg.get("watch_check_per_run", 200))
    cursor = state.watch_cursor() % len(watched)
    batch = watched[cursor:cursor + per_run]
    if cursor + per_run > len(watched):
        batch += watched[:(cursor + per_run) % len(watched)]
    state.set_watch_cursor((cursor + per_run) % len(watched))

    names = state.watched()
    details = steam.get_app_details(batch)
    removal_words = cfg.get("removal_keywords", [])
    sent = 0

    for appid in batch:
        if sent >= budget:
            break
        name = names.get(str(appid)) or str(appid)
        data = details.get(appid)
        known = state.last_price(appid)

        if data is None:
            # карточку Steam не отдаёт: игру сняли с продажи или скрыли
            if known[0] is not None or known[1] is not None:
                if dry_run:
                    log.info("[dry-run] %s: карточка исчезла из Steam", name)
                    sent += 1
                    continue
                if notifier.send(removal_message(name, appid, "card")):
                    state.inc_sent()
                    sent += 1
            continue

        price, discount = price_info(data)
        old_price, old_discount = state.last_price(appid)

        # цена пропала, но игра не бесплатная — больше не продаётся
        if old_price is not None and price is None and not data.get("is_free"):
            if dry_run:
                log.info("[dry-run] %s: цена исчезла (было %s)", name, old_price)
                sent += 1
                continue
            if notifier.send(removal_message(name, appid, "price")):
                state.inc_sent()
                sent += 1

        # скидка изменилась — это тоже интересно списку
        changed = old_price is not None and (
            (discount and discount > 0 and discount != old_discount)
            or (price is not None and price < old_price)
        )
        state.set_price(appid, price, discount)
        if changed and sent < budget:
            if dry_run:
                log.info("[dry-run] цена %s: %s -> %s (скидка %s)",
                         name, old_price, price, discount)
                sent += 1
                continue
            if notifier.send(price_message(name, appid, old_price, price, discount)):
                state.inc_sent()
                sent += 1

        # новости только про снятие с продажи
        seen_news = state.news_seen(appid)
        for item in steam.get_news(appid):
            if sent >= budget:
                break
            if item["guid"] in seen_news:
                continue
            if not is_removal_news(item["title"], removal_words):
                state.add_news(appid, item["guid"])
                continue
            if dry_run:
                log.info("[dry-run] снятие с продажи %s: %s", name, item["title"])
                sent += 1
                continue
            if notifier.send(news_message(f"{name} — снятие с продажи", item)):
                state.add_news(appid, item["guid"])
                state.inc_sent()
                sent += 1
    return sent


def run_cycle(cfg: dict, state, steam, notifier, dry_run: bool = False) -> dict:
    today_year = current_year()
    limit = int(cfg.get("max_messages_per_run", 60))
    summary = {"cards": 0, "candidates": 0, "hits": 0, "sent": 0}

    candidates, crawled, all_done = crawl_round(cfg, state, steam, today_year)
    summary["cards"] = len(crawled)
    summary["candidates"] = len(candidates)

    hits = verify(candidates, cfg, steam, today_year)
    summary["hits"] = len(hits)
    annotate(hits, cfg, state, steam, today_year)
    sent = send_app_hits(hits, cfg, state, notifier, dry_run)
    summary["sent"] += sent

    seed_watchlist(cfg, state, steam)
    summary["sent"] += sync_watched(cfg, state, steam, notifier, dry_run,
                                    max(0, limit - sent))

    if not dry_run:
        hit_ids = {h["appid"] for h in hits}
        pending = set(state.pending())
        state.mark_seen([a for a in crawled if a not in hit_ids and a not in pending])
        if all_done:
            state.finish_round()
        state.mark_run()
        state.save()

    progress = {key: entry["pos"] for key, entry in state.data.get("crawls", {}).items()}
    log.info("карточек просмотрено: %d, кандидатов: %d, хитов: %d, отправлено: %d, "
             "позиции: %s, проходов: %d, слежение: %d игр",
             summary["cards"], summary["candidates"], summary["hits"], summary["sent"],
             progress, int(state.data.get("crawl_rounds", 0)), len(state.watched()))
    return summary
