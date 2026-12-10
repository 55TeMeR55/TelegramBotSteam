"""Состояние бота: перебор Steam, пользователи и их списки.

Файл state/state.json коммитится GitHub Actions, поэтому состояние
сохраняется прямо в репозитории. Списки appid (сотни тысяч) хранятся
сжатыми (gzip + base64), чтобы файл не разрастался.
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


def bag_defaults() -> dict:
    """Данные одного пользователя."""
    return {
        "chat_id": None,
        "settings": {},
        "seen_b64": "",
        "sent_b64": "",
        "steam_wl_b64": "",
        "sg_wl_b64": "",
        "library_b64": "",
        "watched": {},
        "watch_seed": [],
        "watch_cursor": 0,
        "pending_names": [],
        "sg_page": 1,
        "sg_done": False,
        "wl_seeded": False,
        "seen_news": {},
        "watched_price": {},
        "pending": [],
        "onboarded": False,
        "msg_ids": [],
        "sent_names": [],
        "gog_titles": [],
        "gog_offset": 0,
        "gog_done": False,
    }


class Bag:
    """Состояние одного пользователя."""

    def __init__(self, data: dict):
        self.data = data
        for key, value in bag_defaults().items():
            self.data.setdefault(key, value)

    # --- списки appid ----------------------------------------------------
    def _get_ids(self, key: str) -> set:
        return decode_ids(self.data.get(key, ""))

    def _set_ids(self, key: str, appids) -> None:
        self.data[key] = encode_ids(self._get_ids(key) | {int(i) for i in appids})

    def seen(self) -> set:
        return self._get_ids("seen_b64")

    def mark_seen(self, appids) -> None:
        self._set_ids("seen_b64", appids)

    def sent(self) -> set:
        return self._get_ids("sent_b64")

    def mark_sent(self, appids) -> None:
        self._set_ids("sent_b64", appids)

    def steam_wishlist(self) -> set:
        return self._get_ids("steam_wl_b64")

    def set_steam_wishlist(self, appids) -> None:
        self._set_ids("steam_wl_b64", appids)

    def sg_wishlist(self) -> set:
        return self._get_ids("sg_wl_b64")

    def set_sg_wishlist(self, appids) -> None:
        self._set_ids("sg_wl_b64", appids)

    def library(self) -> set:
        return self._get_ids("library_b64")

    def set_library(self, appids) -> None:
        self._set_ids("library_b64", appids)

    # --- настройки, очередь, слежение -------------------------------------
    def settings(self) -> dict:
        return dict(self.data.get("settings", {}))

    def update_settings(self, values: dict) -> None:
        self.data.setdefault("settings", {}).update(values)

    def remember_msg(self, message_id: int) -> None:
        """id отправленного сообщения, чтобыlater удалять из чата."""
        ids = self.data.get("msg_ids", [])
        ids.append(int(message_id))
        self.data["msg_ids"] = ids[-1000:]

    def msg_ids(self) -> list:
        return [int(i) for i in self.data.get("msg_ids", [])]

    def gog_titles(self) -> set:
        return set(self.data.get("gog_titles", []))

    def add_gog_titles(self, titles) -> None:
        known = set(self.data.get("gog_titles", []))
        known.update(titles)
        self.data["gog_titles"] = sorted(known)

    def in_gog(self, title: str) -> bool:
        return title in self.gog_titles()

    def clear_msg_ids(self) -> None:
        self.data["msg_ids"] = []

    def remember_sent_name(self, name: str) -> None:
        names = self.data.get("sent_names", [])
        names.append(name)
        self.data["sent_names"] = names[-60:]

    def sent_names_list(self, limit: int = 25) -> list:
        return self.data.get("sent_names", [])[-limit:]

    def reset_sent(self) -> int:
        """Списки отправленного и просмотренного обнуляются, игры придут снова."""
        count = len(self.sent())
        self.data["sent_b64"] = ""
        self.data["seen_b64"] = ""
        self.data["sent_names"] = []
        return count

    def pending(self) -> list:
        return [int(i) for i in self.data["pending"]]

    def push_pending(self, appids) -> None:
        self.data["pending"] = sorted(set(self.data["pending"]) | {int(i) for i in appids})

    def pop_pending(self, appid: int) -> None:
        queue = set(self.pending())
        queue.discard(int(appid))
        self.data["pending"] = sorted(queue)

    def watched(self) -> dict:
        return dict(self.data["watched"])

    def remember_watched(self, appid: int, name: str) -> None:
        self.data["watched"][str(appid)] = name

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

    def pending_names(self) -> list:
        return list(self.data["pending_names"])

    def push_pending_names(self, names) -> None:
        known = set(self.data["pending_names"])
        known.update(names)
        self.data["pending_names"] = sorted(known)

    def pop_pending_names(self, count: int) -> list:
        taken = self.data["pending_names"][:count]
        self.data["pending_names"] = self.data["pending_names"][count:]
        return taken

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


def _empty() -> dict:
    return {
        "crawls": {},            # sort_by -> {pos, done}: позиции перебора Steam
        "crawl_rounds": 0,
        "users": {},            # chat_id -> данные пользователя
        "update_offset": 0,      # последний обработанный update id
        "sent_total": 0,
        "last_run": None,
        "gog_titles_b64": "",    # кэш названий каталога GOG (gzip+base64)
        "gog_offset": 0,
        "gog_done": False,
    }


LEGACY_KEYS = ("seen_b64", "sent_b64", "steam_wl_b64", "sg_wl_b64", "library_b64",
               "watched", "watch_seed", "watch_cursor", "pending_names", "sg_page",
               "sg_done", "csv_seeded", "wl_seeded", "seen_news", "watched_price", "pending")


class StateStore:
    def __init__(self, path: Path = DEFAULT_STATE_PATH):
        self.path = Path(path)
        if self.path.exists():
            self.data = json.loads(self.path.read_text(encoding="utf-8"))
        else:
            self.data = _empty()
        for key, value in _empty().items():
            self.data.setdefault(key, value)

    def migrate(self, chat_id) -> None:
        """Старое состояние одного владельца -> профиль пользователя."""
        users = self.data.setdefault("users", {})
        if users:
            return
        raw = bag_defaults()
        raw["chat_id"] = str(chat_id)
        raw["active"] = True
        for key in LEGACY_KEYS:
            if key in self.data:
                raw[key] = self.data.pop(key)
        users[str(chat_id)] = raw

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

    # --- пользователи ----------------------------------------------------
    def bags(self) -> dict:
        users = self.data.setdefault("users", {})
        return {str(chat_id): Bag(raw) for chat_id, raw in users.items()
                if raw.get("active", True)}

    def bag(self, chat_id) -> Bag:
        users = self.data.setdefault("users", {})
        raw = users.setdefault(str(chat_id), bag_defaults())
        raw["chat_id"] = str(chat_id)
        raw["active"] = True
        return Bag(raw)

    def deactivate(self, chat_id) -> None:
        raw = self.data.get("users", {}).get(str(chat_id))
        if raw:
            raw["active"] = False

    # --- каталог GOG ------------------------------------------------------
    def gog_titles(self) -> set:
        blob = self.data.get("gog_titles_b64", "")
        if not blob:
            return set()
        return set(gzip.decompress(base64.b64decode(blob)).decode().split("\n"))

    def gog_add(self, titles) -> None:
        known = self.gog_titles()
        known.update(t for t in titles if t)
        text = "\n".join(sorted(known))
        self.data["gog_titles_b64"] = base64.b64encode(gzip.compress(text.encode())).decode()

    def gog_offset(self) -> int:
        return int(self.data.get("gog_offset", 0))

    def set_gog_offset(self, offset: int) -> None:
        self.data["gog_offset"] = int(offset)

    def gog_done(self) -> bool:
        return bool(self.data.get("gog_done", False))

    def set_gog_done(self, done: bool) -> None:
        self.data["gog_done"] = bool(done)

    # --- служба -----------------------------------------------------------
    def update_offset(self) -> int:
        return int(self.data.get("update_offset", 0))

    def set_update_offset(self, offset: int) -> None:
        self.data["update_offset"] = int(offset)

    def inc_sent(self, count: int = 1) -> None:
        self.data["sent_total"] = int(self.data.get("sent_total", 0)) + count

    def mark_run(self) -> None:
        self.data["last_run"] = datetime.now(timezone.utc).isoformat()

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(
            json.dumps(self.data, separators=(",", ":"), ensure_ascii=False),
            encoding="utf-8",
        )
