"""Telegram Bot API: отправка сообщений и приём команд."""

import logging
import time

import requests

log = logging.getLogger("steambot.telegram")


class TelegramBot:
    def __init__(self, token: str, session: requests.Session | None = None):
        self.token = token
        self.base = f"https://api.telegram.org/bot{token}"
        self.session = session or requests.Session()
        self._last_sent = 0.0

    def _post(self, method: str, payload: dict) -> dict | None:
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
                    return data
                if response.status_code == 429:
                    time.sleep(data.get("parameters", {}).get("retry_after", 5))
                    continue
                log.warning("Telegram %s -> %s: %s", method, response.status_code,
                            data.get("description"))
                return None
            except (requests.RequestException, ValueError) as exc:
                log.warning("Telegram %s: %s", method, exc)
                time.sleep(2 ** attempt)
        return None

    def send(self, chat_id, text: str, photo_url: str | None = None,
             reply_markup: list | None = None) -> int:
        """Картинка красивее, но при неудаче уходим в обычный текст.
        Возвращает id сообщения (0 — не отправлено)."""
        markup = {"inline_keyboard": reply_markup} if reply_markup else None
        photo_payload = {"chat_id": chat_id, "photo": photo_url, "caption": text,
                         "parse_mode": "HTML"}
        text_payload = {"chat_id": chat_id, "text": text, "parse_mode": "HTML",
                        "disable_web_page_preview": True}
        # Telegram принимает reply_markup только как объект; null в payload ломает запрос
        if markup:
            photo_payload["reply_markup"] = markup
            text_payload["reply_markup"] = markup
        if photo_url:
            data = self._post("sendPhoto", photo_payload)
            if data:
                return int(data["result"]["message_id"])
        data = self._post("sendMessage", text_payload)
        return int(data["result"]["message_id"]) if data else 0

    def delete_message(self, chat_id, message_id: int) -> bool:
        return bool(self._post("deleteMessage", {"chat_id": chat_id,
                                                 "message_id": int(message_id)}))

    def answer_callback(self, callback_id: str, text: str = "") -> bool:
        return bool(self._post("answerCallbackQuery",
                               {"callback_query_id": callback_id, "text": text}))

    def get_updates(self, offset: int, limit: int = 50) -> tuple:
        """Команды пользователей: (updates, новый offset)."""
        data = self._post("getUpdates", {"offset": offset + 1, "limit": limit, "timeout": 3})
        updates = (data or {}).get("result", [])
        if not updates:
            return [], offset
        return updates, max(int(u["update_id"]) for u in updates)

    def file_text(self, file_id: str) -> str:
        """Текст файла, который пользователь прислал боту."""
        data = self._post("getFile", {"file_id": file_id})
        path = (data or {}).get("result", {}).get("file_path")
        if not path:
            return ""
        try:
            response = self.session.get(f"https://api.telegram.org/file/bot{self.token}/{path}",
                                        timeout=60)
        except requests.RequestException:
            return ""
        return response.text
