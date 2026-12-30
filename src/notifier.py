"""
Module gửi cảnh báo Telegram / Discord kèm chống spam (cooldown theo từng mã & loại tín hiệu).
"""

from __future__ import annotations

import logging
import os
import time
from dataclasses import dataclass, field

import requests

logger = logging.getLogger(__name__)


@dataclass
class AlertNotifier:
    telegram_bot_token: str = ""
    telegram_chat_id: str = ""
    discord_webhook_url: str = ""
    cooldown_seconds: int = 300
    _last_sent: dict[tuple[str, str], float] = field(default_factory=dict)

    @classmethod
    def from_env(cls) -> "AlertNotifier":
        return cls(
            telegram_bot_token=os.getenv("TELEGRAM_BOT_TOKEN", "").strip(),
            telegram_chat_id=os.getenv("TELEGRAM_CHAT_ID", "").strip(),
            discord_webhook_url=os.getenv("DISCORD_WEBHOOK_URL", "").strip(),
            cooldown_seconds=int(os.getenv("ALERT_COOLDOWN_SEC", "300")),
        )

    def should_send(self, symbol: str, alert_type: str, now: float | None = None) -> bool:
        ts = now if now is not None else time.time()
        key = (symbol.upper(), alert_type)
        prev = self._last_sent.get(key)
        if prev is not None and (ts - prev) < self.cooldown_seconds:
            return False
        self._last_sent[key] = ts
        return True

    def send(self, symbol: str, alert_type: str, message: str, force: bool = False) -> bool:
        if not force and not self.should_send(symbol, alert_type):
            return False

        logger.info("\n%s\n", message)
        sent_any = False

        if self.telegram_bot_token and self.telegram_chat_id:
            try:
                url = f"https://api.telegram.org/bot{self.telegram_bot_token}/sendMessage"
                r = requests.post(
                    url,
                    json={
                        "chat_id": self.telegram_chat_id,
                        "text": message,
                        "parse_mode": "HTML",
                        "disable_web_page_preview": True,
                    },
                    timeout=8,
                )
                r.raise_for_status()
                sent_any = True
            except Exception as exc:
                logger.error("Gửi Telegram thất bại: %s", exc)

        if self.discord_webhook_url:
            try:
                clean_msg = message.replace("<b>", "**").replace("</b>", "**").replace("<code>", "`").replace("</code>", "`")
                r = requests.post(self.discord_webhook_url, json={"content": clean_msg}, timeout=8)
                r.raise_for_status()
                sent_any = True
            except Exception as exc:
                logger.error("Gửi Discord thất bại: %s", exc)

        return sent_any
