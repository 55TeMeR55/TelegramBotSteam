"""Состояние бота: какие appid уже обработаны, новости, цены, позиция перебора Steam.

Файл state/state.json коммитится GitHub Actions, поэтому состояние
сохраняется прямо в репозитории. Список просмотренных appid (их до
сотен тысяч) хранится сжаттым (gzip + base64), чтобы файл не разрастался.
"""

import base64
import gzip
import json
from datetime import datetime, timezone
from pathlib import Path

DEFAULT_STATE_PATH = Path(__file__).resolve().parent.parent / "state" / "state.json"


def encode_ids(ids) -> str:
    text = "\n".join(str(int(i)) for i in sorted(set(ids)))
    if not text:
        return ""
    return base64.b64encode(gzip.compress(text.encode())).decode()


def decode_ids(blob: str) -> set:
    if not blob:
        return set()
    return {int(x) for x in gzip.decompress(base64.b64decode(blob)).split() if x}


def _empty() -> dict:
    return {
        "seen_b64": "",          # appid, про которые уже всё известно
        "sent_b64": "",          # appid, сообщения о которых уже отправлены
        "steam_wl_b64": "",      # вишлист Steam
        "sg_wl_b64": "",         # вишлист stopgame
        "library_b64": "",       # библиотека Steam
        "crawls": {},            # sort_by -> {pos, done}: позиции перебора Steam
        "crawl_rounds": 0,       # сколько полных проходов сделано
        "pending": [],           # appid с хитом, сообщение не отправлено
        "watched": {},           # appid -> имя (список слежения)
        "watch_seed": [],        # appid, которым ещё не помечены архивные новости
        "watch_cursor": 0,       # с какой игры слежения начинать следующий цикл
        "pending_names": [],     # имена из вишлиста stopgame, не переведённые в appid
        "sg_page": 1,            # следующая страница вишлиста stopgame
        "sg_done": False,
        "csv_seeded": False,
        "seen_news": {},         # appid -> guid отправленных новостей
        "watched_price": {},     # appid -> [цена, скидка] прошлого замера
        "sent_total": 0,
        "last_run": None,
    }


class StateStore:
    def __init__(self, path: Path = DEFAULT_STATE_PATH):
        self.path = Path(path)
        if self.path.exists():
            self.data = json.loads(self.path.read_text(encoding="utf-8"))
        else:
            self.data = _empty()
        for key, value in _empty().items():
            self.data.setdefault(key, value)

    # --- просмотренные appid --------------------------------------------
    def seen(self) -> set:
        return decode_ids(self.data["seen_b64"])

    def mark_seen(self, appids) -> None:
        self.data["seen_b64"] = encode_ids(self.seen() | {int(i) for i in appids})

    def unmark_seen(self, appids) -> None:
        drop = {int(i) for i in appids}
        self.data["seen_b64"] = encode_ids(self.seen() - drop)

    # --- уже отправленные игры (защита от повторов) -----------------------
    def sent(self) -> set:
        return decode_ids(self.data.get("sent_b64", ""))

    def mark_sent(self, appids) -> None:
        self.data["sent_b64"] = encode_ids(self.sent() | {int(i) for i in appids})

    # --- списки, по которым ставятся пометки ------------------------------
    def steam_wishlist(self) -> set:
        return decode_ids(self.data.get("steam_wl_b64", ""))

    def set_steam_wishlist(self, appids) -> None:
        self.data["steam_wl_b64"] = encode_ids(self.steam_wishlist() | {int(i) for i in appids})

    def sg_wishlist(self) -> set:
        return decode_ids(self.data.get("sg_wl_b64", ""))

    def set_sg_wishlist(self, appids) -> None:
        self.data["sg_wl_b64"] = encode_ids(self.sg_wishlist() | {int(i) for i in appids})

    def library(self) -> set:
        return decode_ids(self.data.get("library_b64", ""))

    def set_library(self, appids) -> None:
        self.data["library_b64"] = encode_ids({int(i) for i in appids})

    # --- перебор истории -------------------------------------------------
    def crawl_entry(self, sort_by: str) -> dict:
        crawls = self.data.setdefault("crawls", {})
        return crawls.setdefault(sort_by, {"pos": 0, "done": False})

    def all_crawls_done(self) -> bool:
        crawls = self.data.get("crawls") or {}
        return bool(crawls) and all(entry.get("done") for entry in crawls.values())

    def finish_round(self) -> None:
        self.data["crawl_rounds"] = int(self.data.get("crawl_rounds", 0)) + 1
        for entry in (self.data.get("crawls") or {}).values():
            entry["pos"] = 0
            entry["done"] = False

    # --- очередь неотправленных -----------------------------------------
    def pending(self) -> list:
        return [int(i) for i in self.data["pending"]]

    def push_pending(self, appids) -> None:
        self.data["pending"] = sorted(set(self.data["pending"]) | {int(i) for i in appids})

    def pop_pending(self, appid: int) -> None:
        queue = set(self.pending())
        queue.discard(int(appid))
        self.data["pending"] = sorted(queue)

    # --- список слежения -------------------------------------------------
    def watched(self) -> dict:
        return dict(self.data["watched"])

    def remember_watched(self, appid: int, name: str) -> None:
        self.data["watched"][str(appid)] = name

    def forget_watched(self, appid: int) -> None:
        self.data["watched"].pop(str(appid), None)
        queue = set(self.data["watch_seed"])
        queue.discard(int(appid))
        self.data["watch_seed"] = sorted(queue)

    def watch_seed(self) -> list:
        return [int(i) for i in self.data["watch_seed"]]

    def push_watch_seed(self, appids) -> None:
        self.data["watch_seed"] = sorted(set(self.data["watch_seed"]) | {int(i) for i in appids})

    def pop_watch_seed(self, appid: int) -> None:
        queue = set(self.data["watch_seed"])
        queue.discard(int(appid))
        self.data["watch_seed"] = sorted(queue)

    def watch_cursor(self) -> int:
        return int(self.data.get("watch_cursor", 0))

    def set_watch_cursor(self, pos: int) -> None:
        self.data["watch_cursor"] = int(pos)

    # --- вишлист stopgame ------------------------------------------------
    def pending_names(self) -> list:
        return list(self.data["pending_names"])

    def push_pending_names(self, names) -> None:
        known = set(self.data["pending_names"])
        for name in names:
            if name not in known:
                known.add(name)
        self.data["pending_names"] = sorted(known)

    def pop_pending_names(self, count: int) -> list:
        taken = self.data["pending_names"][:count]
        self.data["pending_names"] = self.data["pending_names"][count:]
        return taken

    # --- новости и цены --------------------------------------------------
    def news_seen(self, appid: int) -> set:
        return set(self.data["seen_news"].get(str(appid), []))

    def add_news(self, appid: int, guid: str) -> None:
        bucket = self.data["seen_news"].setdefault(str(appid), [])
        if guid not in bucket:
            bucket.append(guid)

    def last_price(self, appid: int) -> tuple:
        value = self.data["watched_price"].get(str(appid))
        return (value[0], value[1]) if value else (None, None)

    def set_price(self, appid: int, price, discount) -> None:
        self.data["watched_price"][str(appid)] = [price, discount]

    # --- служба -----------------------------------------------------------
    def inc_sent(self, count: int = 1) -> None:
        self.data["sent_total"] += count

    def mark_run(self) -> None:
        self.data["last_run"] = datetime.now(timezone.utc).isoformat()

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(
            json.dumps(self.data, separators=(",", ":"), ensure_ascii=False),
            encoding="utf-8",
        )
