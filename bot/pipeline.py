"""Один цикл бота: новые карточка Steam -> фильтры -> Telegram."""

import logging

from .filters import classify, current_year, price_info
from .messages import app_message, news_message, price_message

log = logging.getLogger("steambot")


def discover(cfg: dict, state, steam) -> dict:
    """Свежие appid из Steam-стора: страницы релизов, теги, поиск по словам, главная."""
    seen = state.seen()
    pending = set(state.pending())
    cand = {}

    def take(cards):
        for card in cards:
            appid = card["appid"]
            if appid in seen and appid not in pending:
                continue
            cand.setdefault(appid, card)

    take(steam.scan(int(cfg.get("scan_pages", 4)), sort_by="Released_DESC"))

    for tag in cfg.get("remake_tag_ids", [5708, 1693, 14720]):
        take(steam.scan(int(cfg.get("tag_scan_pages", 1)), tags=tag,
                        sort_by="Released_DESC"))

    for term in cfg.get("search_terms", []):
        take(steam.scan(int(cfg.get("term_scan_pages", 1)), term=term,
                        sort_by="Released_DESC"))

    take(steam.featured_new_releases())
    return cand


def send_app_hits(hits: list, cfg: dict, state, notifier, dry_run: bool) -> int:
    """Самые старые игры — в начале; очередь на следующий запуск не теряем."""
    limit = int(cfg.get("max_messages_per_run", 20))
    ordered = sorted(hits, key=lambda h: (h.get("year") or 9999, h["appid"]))

    if dry_run:
        for info in ordered:
            log.info("[dry-run] %s", app_message(info).replace("\n", " | "))
        return 0

    sent = 0
    for info in ordered[:limit]:
        if notifier.send(app_message(info), photo_url=info.get("header_image")):
            state.mark_seen([info["appid"]])
            state.pop_pending(info["appid"])
            state.inc_sent()
            sent += 1
        else:
            state.push_pending([info["appid"]])
    if len(ordered) > limit:
        state.push_pending([h["appid"] for h in ordered[limit:]])
    return sent


def resolve_watchlist(cfg: dict, state, steam) -> list:
    """Список слежения: appid из config + имена, которые переводим в appid."""
    watched = [int(a) for a in cfg.get("watched_appids", [])]
    for term in cfg.get("watched_searches", []):
        for item in steam.find_by_name(term)[:1]:
            appid = item["appid"]
            if appid not in watched:
                watched.append(appid)
            if str(appid) not in state.watched():
                state.remember_watched(appid, item.get("title") or term)
                # архив новостей помечаем прочитанным, чтобы не вывалить всё сразу
                for news in steam.get_news(appid):
                    state.add_news(appid, news["guid"])
    return watched


def sync_watched(cfg: dict, state, steam, notifier, dry_run: bool, watched: list) -> int:
    """Слежение за списком: новости игр и изменения цен."""
    if not watched:
        return 0

    sent = 0
    names = state.watched()
    details = steam.get_app_details(watched)

    for appid in watched:
        name = names.get(str(appid)) or str(appid)

        # новости
        seen_news = state.news_seen(appid)
        fresh = [i for i in steam.get_news(appid) if i["guid"] not in seen_news]
        for item in fresh[: int(cfg.get("max_news_per_app", 5))]:
            if dry_run:
                log.info("[dry-run] новость %s: %s", name, item["title"])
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
        changed = (
            discount and discount > 0 and discount != old_discount
        ) or (
            price is not None and old_price is not None and price < old_price
        )
        state.set_price(appid, price, discount)
        if changed:
            if dry_run:
                log.info("[dry-run] цена %s: %s -> %s (скидка %s)",
                         name, old_price, price, discount)
                continue
            if notifier.send(price_message(name, appid, old_price, price, discount)):
                state.inc_sent()
                sent += 1
    return sent


def run_cycle(cfg: dict, state, steam, notifier, dry_run: bool = False) -> dict:
    today_year = current_year()
    summary = {"candidates": 0, "checked": 0, "hits": 0, "sent": 0}

    candidates = discover(cfg, state, steam)
    summary["candidates"] = len(candidates)

    todo = list(state.pending()) + [a for a in candidates if a not in state.seen()]
    todo = todo[: int(cfg.get("max_details_per_run", 200))]

    if not state.data["seeded"]:
        # первый запуск: то, что уже лежит на витрине, считаем известным
        state.seed(sorted(set(candidates) | state.seen()))
        state.mark_run()
        if not dry_run:
            state.save()
            notifier.send(
                f"✅ Бот включился. Записал baseline из {len(candidates)} свежих карточек Steam, "
                "теперь сообщу только о новых."
            )
        log.info("Baseline записан: %d карточек", len(candidates))
        return summary

    details = steam.get_app_details(todo)
    summary["checked"] = len(details)

    hits = []
    for appid, data in details.items():
        info = classify(appid, data, cfg, today_year,
                       candidates.get(appid, {}).get("tag_ids"))
        if info:
            hits.append(info)
    summary["hits"] = len(hits)

    # карточки, которые разобрали и не отправили, больше не трогаем
    hit_ids = {h["appid"] for h in hits}
    if not dry_run:
        state.mark_seen([a for a in details if a not in hit_ids])

    summary["sent"] += send_app_hits(hits, cfg, state, notifier, dry_run)
    watched = resolve_watchlist(cfg, state, steam)
    summary["sent"] += sync_watched(cfg, state, steam, notifier, dry_run, watched)

    if not dry_run:
        state.mark_run()
        state.save()
    log.info("кандидатов: %d, карточек проверено: %d, хитов: %d, отправлено: %d",
            summary["candidates"], summary["checked"], summary["hits"], summary["sent"])
    return summary
