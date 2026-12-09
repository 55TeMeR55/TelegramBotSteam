"""Загрузка конфигурации (config.json) и секретов (.env / переменные окружения)."""

import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ENV_FILE = ROOT / ".env"
CONFIG_FILE = ROOT / "config.json"


def load_dotenv(path: Path = ENV_FILE) -> None:
    """Ключи из .env кладём в окружение, не перетирая уже заданное."""
    if not path.exists():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


def load_config() -> dict:
    load_dotenv()
    cfg = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
    cfg["telegram_bot_token"] = os.environ.get("TELEGRAM_BOT_TOKEN", "")
    cfg["telegram_chat_id"] = os.environ.get("TELEGRAM_CHAT_ID", "")
    cfg["steam_lang"] = os.environ.get("STEAM_LANG", "english")
    cfg["steam_cc"] = os.environ.get("STEAM_CC", "US")
    cfg["steam_api_key"] = os.environ.get("STEAM_API_KEY", cfg.get("steam_api_key", ""))
    cfg["bot_encryption_key"] = os.environ.get("BOT_ENCRYPTION_KEY",
                                               cfg.get("bot_encryption_key", ""))
    # в непрерывном цикле перебор короче, чтобы ответы в чате приходили быстрее
    if os.environ.get("CRAWL_PAGES"):
        cfg["crawl_pages_per_run"] = int(os.environ["CRAWL_PAGES"])
    return cfg


def validate(cfg: dict) -> None:
    missing = [name for name, value in (("TELEGRAM_BOT_TOKEN", cfg["telegram_bot_token"]),
                                        ("TELEGRAM_CHAT_ID", cfg["telegram_chat_id"])) if not value]
    if missing:
        raise SystemExit(
            "Не задано: " + ", ".join(missing)
            + ". Локально — положи значения в .env, на GitHub — в Secrets репозитория."
        )
