"""Один цикл бота: перебор Steam-стора -> фильтры -> карточки игр в Telegram."""

import logging
import time

from .filters import classify, classify_card, current_year
from .messages import app_message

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
    pages_left = int(cfg.get("crawl_pages_per_run", 60))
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
            if batch is None:
                break            # запрос не прошёл: позицию сохраняем, повторим в следующий цикл
            if not batch:
                entry["done"] = True
                break
            cards.extend(batch)
            entry["pos"] += 25
            time.sleep(steam.sleep)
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
    limit = int(cfg.get("verify_per_run", 120))
    batch = candidates[:limit]
    details = steam.get_app_details([card["appid"] for card in batch])
    hits = []
    for card in batch:
        info = classify(card["appid"], details.get(card["appid"]), cfg, today_year,
                       card.get("tag_ids"))
        if info:
            hits.append(info)
    return hits


def send_app_hits(hits: list, cfg: dict, state, notifier, dry_run: bool) -> int:
    """Самые старые игры — в начале. Очередь на следующий запуск не теряем."""
    ordered = sorted(hits, key=lambda h: (h.get("year") or 9999, h["appid"]))
    limit = int(cfg.get("max_messages_per_run", 40))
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
            state.pop_pending(info["appid"])
            state.inc_sent()
            sent += 1
        else:
            state.push_pending([info["appid"]])
    return sent


def run_cycle(cfg: dict, state, steam, notifier, dry_run: bool = False) -> dict:
    today_year = current_year()
    summary = {"cards": 0, "candidates": 0, "hits": 0, "sent": 0}

    candidates, crawled, all_done = crawl_round(cfg, state, steam, today_year)
    summary["cards"] = len(crawled)
    summary["candidates"] = len(candidates)

    hits = verify(candidates, cfg, steam, today_year)
    summary["hits"] = len(hits)
    summary["sent"] = send_app_hits(hits, cfg, state, notifier, dry_run)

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
             "позиции: %s, проходов: %d",
             summary["cards"], summary["candidates"], summary["hits"], summary["sent"],
             progress, int(state.data.get("crawl_rounds", 0)))
    return summary
