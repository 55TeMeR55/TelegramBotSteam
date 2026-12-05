"""Отправка сообщений в Telegram через Bot API."""

import logging
import time

import requests

log = logging.getLogger("steambot.telegram")


class TelegramNotifier:
    def __init__(self, token: str, chat_id: str, session: requests.Session | None = None):
        self.base = f"https://api.telegram.org/bot{token}"
        self.chat_id = chat_id
        self.session = session or requests.Session()
        self._last_sent = 0.0

    def _post(self, method: str, payload: dict) -> bool:
        payload["chat_id"] = self.chat_id
        for attempt in range(3):
            # Telegram ограничивает ~1 сообщение в секунду в один чат
            wait = 1.1 - (time.time() - self._last_sent)
            if wait > 0:
                time.sleep(wait)
            try:
                response = self.session.post(f"{self.base}/{method}", json=payload, timeout=30)
                data = response.json()
                if data.get("ok"):
                    self._last_sent = time.time()
                    return True
                if response.status_code == 429:
                    time.sleep(data.get("parameters", {}).get("retry_after", 5))
                    continue
                log.warning("Telegram %s -> %s: %s", method, response.status_code,
                            data.get("description"))
                return False
            except (requests.RequestException, ValueError) as exc:
                log.warning("Telegram %s: %s", method, exc)
                time.sleep(2 ** attempt)
        return False

    def send(self, text: str, photo_url: str | None = None) -> bool:
        """Картинка + подпись красивее, но при неудаче уходим в обычный текст."""
        if photo_url:
            if self._post("sendPhoto", {"photo": photo_url, "caption": text, "parse_mode": "HTML"}):
                return True
        return self._post("sendMessage", {
            "text": text,
            "parse_mode": "HTML",
            "disable_web_page_preview": True,
        })
