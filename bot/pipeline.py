"""Один цикл бота: перебор Steam -> фильтры -> Telegram, плюс слежение за списком."""

import logging
import time

from .filters import classify, classify_card, current_year, price_info
from .messages import app_message, news_message, price_message
from .wishlist import load_csv, stopgame_page

log = logging.getLogger("steambot")

DEFAULT_SOURCES = [{"sort_by": "Released_DESC"}, {"sort_by": "Name_ASC"}]


def crawl_round(cfg: dict, state, steam, today_year: int) -> tuple:
    """Перебор страниц поиска с сохранёнными позициями по каждому сортировщику.

    Released_DESC даёт свежие релизы, Name_ASC проходит все приложения Steam
    алфавитом — только так видны игры, выпущенные до 2014 года.
    Возвращает (кандидаты, все просмотренные appid, все ли источники кончились).
    """
    sources = cfg.get("crawl_sources") or DEFAULT_SOURCES
    pages_left = int(cfg.get("crawl_pages_per_run", 20))
    cards = []
    all_done = True

    for source in sources:
        sort_by = source["sort_by"]
        entry = state.crawl_entry(sort_by)
        if entry["done"]:
            continue
        all_done = False
        for _ in range(pages_left):
            batch = steam.search_cards(entry["pos"], sort_by=sort_by,
                                       filter_type=source.get("filter", "game"))
            if not batch:
                entry["done"] = True
                break
            cards.extend(batch)
            entry["pos"] += 25
            time.sleep(steam.sleep)
        break  # за один цикл — один источник, чтобы позиции двигались ровно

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
    limit = int(cfg.get("verify_per_run", 60))
    batch = candidates[:limit]
    details = steam.get_app_details([card["appid"] for card in batch])
    hits = []
    for card in batch:
        info = classify(card["appid"], details.get(card["appid"]), cfg, today_year,
                       card.get("tag_ids"))
        if info:
            hits.append(info)
    return hits


def send_app_hits(hits: list, cfg: dict, state, notifier, dry_run: bool,
                 budget: int) -> tuple:
    """Самые старые игры — в начале. Очередь на следующий запуск не теряем."""
    ordered = sorted(hits, key=lambda h: (h.get("year") or 9999, h["appid"]))
    limit = int(cfg.get("max_messages_per_run", 20))
    sent = 0

    if dry_run:
        for info in ordered[:budget]:
            log.info("[dry-run] %s", app_message(info).replace("\n", " | "))
        return 0, budget

    for index, info in enumerate(ordered):
        if sent >= limit:
            state.push_pending([h["appid"] for h in ordered[index:]])
            break
        if notifier.send(app_message(info), photo_url=info.get("header_image")):
            state.mark_seen([info["appid"]])
            state.pop_pending(info["appid"])
            state.inc_sent()
            sent += 1
        else:
            state.push_pending([info["appid"]])
    return sent, max(0, limit - sent)


def seed_watchlist(cfg: dict, state, steam) -> None:
    """Заполняем список слежения: CSV вишлиста Steam и вишлист stopgame."""
    csv_path = cfg.get("wishlist_csv")
    if csv_path and not state.data.get("csv_seeded"):
        try:
            items = load_csv(csv_path)
        except OSError as exc:
            log.warning("не могу прочитать вишлист %s: %s", csv_path, exc)
            items = []
        for appid, name in items:
            if str(appid) not in state.watched():
                state.remember_watched(appid, name)
                state.push_watch_seed([appid])
        state.data["csv_seeded"] = True

    user = cfg.get("stopgame_user")
    if user and not state.data.get("sg_done"):
        page = int(state.data.get("sg_page", 1))
        names = []
        for _ in range(int(cfg.get("sg_pages_per_run", 5))):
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
    names = state.pending_names()[: int(cfg.get("resolve_per_run", 40))]
    for name in names:
        for item in steam.find_by_name(name)[:1]:
            appid = item["appid"]
            if str(appid) not in state.watched():
                state.remember_watched(appid, item.get("title") or name)
                state.push_watch_seed([appid])
    if names:
        state.pop_pending_names(len(names))

    # архив новостей помечаем прочитанным, чтобы не вывалить всё сразу
    for appid in state.watch_seed()[: int(cfg.get("seed_news_per_run", 60))]:
        for news in steam.get_news(appid):
            state.add_news(appid, news["guid"])
        state.pop_watch_seed(appid)

    # игры, которые пользователь прописал вручную
    for appid in [int(a) for a in cfg.get("watched_appids", [])]:
        if str(appid) not in state.watched():
            state.remember_watched(appid, str(appid))
            state.push_watch_seed([appid])


def sync_watched(cfg: dict, state, steam, notifier, dry_run: bool, budget: int) -> int:
    """Слежение за списком: новости и цены. Игры перебираем по кругу."""
    watched = sorted(int(a) for a in state.watched())
    if not watched:
        return 0

    per_run = int(cfg.get("watch_check_per_run", 100))
    cursor = state.watch_cursor() % len(watched)
    batch = watched[cursor:cursor + per_run]
    if cursor + per_run > len(watched):
        batch += watched[:(cursor + per_run) % len(watched)]
    state.set_watch_cursor((cursor + per_run) % len(watched))

    names = state.watched()
    details = steam.get_app_details(batch)
    sent = 0

    for appid in batch:
        if sent >= budget:
            break
        name = names.get(str(appid)) or str(appid)

        # новости
        seen_news = state.news_seen(appid)
        fresh = [i for i in steam.get_news(appid) if i["guid"] not in seen_news]
        for item in fresh[: int(cfg.get("max_news_per_app", 5))]:
            if sent >= budget:
                break
            if dry_run:
                log.info("[dry-run] новость %s: %s", name, item["title"])
                sent += 1
                continue
            if not notifier.send(news_message(name, item)):
                continue
            state.add_news(appid, item["guid"])
            state.inc_sent()
            sent += 1

        # цена / скидка
        data = details.get(appid)
        if not data:
            continue
        price, discount = price_info(data)
        old_price, old_discount = state.last_price(appid)
        # первое измерение только записываем, сообщаем лишь об изменениях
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
    return sent


def run_cycle(cfg: dict, state, steam, notifier, dry_run: bool = False) -> dict:
    today_year = current_year()
    limit = int(cfg.get("max_messages_per_run", 20))
    summary = {"cards": 0, "candidates": 0, "hits": 0, "sent": 0}

    candidates, crawled, all_done = crawl_round(cfg, state, steam, today_year)
    summary["cards"] = len(crawled)
    summary["candidates"] = len(candidates)

    hits = verify(candidates, cfg, steam, today_year)
    summary["hits"] = len(hits)

    sent, budget = send_app_hits(hits, cfg, state, notifier, dry_run, limit)
    summary["sent"] += sent

    seed_watchlist(cfg, state, steam)
    summary["sent"] += sync_watched(cfg, state, steam, notifier, dry_run, budget)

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
