"""Telegram Bot API delivery (sendPhoto with an HTML caption)."""
from __future__ import annotations

from pathlib import Path

import requests

API = "https://api.telegram.org/bot{token}/{method}"


class TelegramError(RuntimeError):
    pass


def send_photo(token: str, chat_id: str, image: str | Path, caption: str, timeout: int = 60) -> dict:
    if not token or not chat_id:
        raise TelegramError("TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID must be set")
    with open(image, "rb") as fh:
        resp = requests.post(
            API.format(token=token, method="sendPhoto"),
            data={"chat_id": chat_id, "caption": caption, "parse_mode": "HTML"},
            files={"photo": (Path(image).name, fh, "image/png")},
            timeout=timeout,
        )
    data = resp.json() if resp.headers.get("content-type", "").startswith("application/json") else {}
    if not resp.ok or not data.get("ok"):
        # never echo the token: the URL contains it
        raise TelegramError(f"Telegram API error {resp.status_code}: {data.get('description', resp.text[:200])}")
    return data["result"]


def send_message(token: str, chat_id: str, text: str, timeout: int = 30) -> dict:
    resp = requests.post(
        API.format(token=token, method="sendMessage"),
        data={"chat_id": chat_id, "text": text},
        timeout=timeout,
    )
    data = resp.json() if resp.headers.get("content-type", "").startswith("application/json") else {}
    if not resp.ok or not data.get("ok"):
        raise TelegramError(f"Telegram API error {resp.status_code}: {data.get('description', resp.text[:200])}")
    return data["result"]
