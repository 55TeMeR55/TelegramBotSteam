"""Точка входа бота.

python main.py --seed          записать baseline свежих карточек и выйти
python main.py --once          один цикл (так запускается GitHub Actions)
python main.py --loop          вечный цикл, --interval секунд
python main.py --dry-run       ничего не отправлять и не сохранять
python main.py --probe 40 220  проверить фильтры на конкретных appid
"""

import argparse
import logging
import sys
import time

from bot.config import load_config, validate
from bot.filters import classify, current_year
from bot.messages import app_message
from bot.pipeline import discover, run_cycle
from bot.steamapi import SteamApi
from bot.storage import StateStore
from bot.telegram import TelegramNotifier


def setup_logging(verbose: bool) -> None:
    logging.basicConfig(
        level=logging.INFO if not verbose else logging.DEBUG,
        format="%(asctime)s %(levelname)s %(name)s | %(message)s",
        datefmt="%H:%M:%S",
        stream=sys.stdout,
    )


def probe(cfg: dict, appids: list) -> None:
    steam = SteamApi(lang=cfg["steam_lang"], cc=cfg["steam_cc"])
    details = steam.get_app_details(appids)
    year = current_year()
    for appid in appids:
        data = details.get(appid)
        if not data:
            print(f"{appid}: карточки нет")
            continue
        info = classify(appid, data, cfg, year)
        if info:
            print(f"{appid}: {app_message(info)}")
        else:
            print(f"{appid}: {data.get('name')} — не проходит фильтры "
                  f"(type={data.get('type')}, release={(data.get('release_date') or {}).get('date')}, "
                  f"genres={data.get('genres')})")


def main() -> None:
    parser = argparse.ArgumentParser(description="Steam release monitor для Telegram")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--seed", action="store_true", help="записать baseline и выйти")
    mode.add_argument("--once", action="store_true", help="один цикл")
    mode.add_argument("--loop", action="store_true", help="работать в цикле")
    parser.add_argument("--interval", type=int, default=1800, help="пауза между циклами, сек")
    parser.add_argument("--dry-run", action="store_true", help="не отправлять и не сохранять")
    parser.add_argument("--probe", nargs="+", type=int, metavar="APPID",
                        help="проверить фильтры на своих appid")
    parser.add_argument("--verbose", action="store_true")
    args = parser.parse_args()

    setup_logging(args.verbose)
    cfg = load_config()

    if args.probe:
        probe(cfg, args.probe)
        return

    steam = SteamApi(lang=cfg["steam_lang"], cc=cfg["steam_cc"],
                     sleep=cfg.get("request_sleep", 0.25))
    state = StateStore()

    if args.seed:
        candidates = discover(cfg, state, steam)
        state.seed(sorted(set(candidates) | state.seen()))
        state.mark_run()
        if not args.dry_run:
            state.save()
        print(f"Baseline записан: {len(candidates)} свежих карточек -> {state.path}")
        return

    if not args.dry_run:
        validate(cfg)
    notifier = TelegramNotifier(cfg["telegram_bot_token"], cfg["telegram_chat_id"])

    if args.loop:
        while True:
            try:
                run_cycle(cfg, state, steam, notifier, dry_run=args.dry_run)
            except Exception as exc:  # не роняем ночной запуск из-за одной ошибки
                logging.getLogger("steambot").error("цикл упал: %s", exc)
            time.sleep(max(60, args.interval))
    else:
        run_cycle(cfg, state, steam, notifier, dry_run=args.dry_run)


if __name__ == "__main__":
    main()
