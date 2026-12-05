"""Состояние бота: какие appid уже обработаны, какие новости и скидки отправлены.

Файл state/state.json коммитится GitHub Actions, поэтому между запусками
состояние сохраняется прямо в репозитории.
"""

import json
from datetime import datetime, timezone
from pathlib import Path

DEFAULT_STATE_PATH = Path(__file__).resolve().parent.parent / "state" / "state.json"
MAX_SEEN = 30000  # столько appid храним; старые вылетают, файл не разрастается


def _empty() -> dict:
    return {
        "seeded": False,          # baseline поиска уже записан
        "seen_apps": [],          # appid, про которых уже всё известно
        "pending": [],            # appid с хитом, но сообщение не отправлено
        "watched": {},            # appid -> имя (список слежения)
        "seen_news": {},          # appid -> список guid отправленных новостей
        "watched_price": {},      # appid -> [цена, скидка] прошлого замера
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

    # --- приложения -------------------------------------------------------
    def seen(self) -> set:
        return {int(i) for i in self.data["seen_apps"]}

    def mark_seen(self, appids) -> None:
        merged = sorted(self.seen() | {int(i) for i in appids})
        self.data["seen_apps"] = merged[-MAX_SEEN:]

    def unmark_seen(self, appids) -> None:
        drop = {int(i) for i in appids}
        self.data["seen_apps"] = sorted(self.seen() - drop)

    def pending(self) -> list:
        return [int(i) for i in self.data["pending"]]

    def push_pending(self, appids) -> None:
        self.data["pending"] = sorted(set(self.data["pending"]) | {int(i) for i in appids})

    def pop_pending(self, appid: int) -> None:
        queue = set(self.pending())
        queue.discard(int(appid))
        self.data["pending"] = sorted(queue)

    def seed(self, appids) -> None:
        self.data["seen_apps"] = sorted({int(i) for i in appids})
        self.data["seeded"] = True

    def watched(self) -> dict:
        return dict(self.data["watched"])

    def remember_watched(self, appid: int, name: str) -> None:
        self.data["watched"][str(appid)] = name

    def forget_watched(self, appid: int) -> None:
        self.data["watched"].pop(str(appid), None)

    # --- новости ----------------------------------------------------------
    def news_seen(self, appid: int) -> set:
        return set(self.data["seen_news"].get(str(appid), []))

    def add_news(self, appid: int, guid: str) -> None:
        bucket = self.data["seen_news"].setdefault(str(appid), [])
        if guid not in bucket:
            bucket.append(guid)

    # --- цены и скидки --------------------------------------------------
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
