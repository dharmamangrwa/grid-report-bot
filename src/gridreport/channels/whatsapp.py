"""WhatsApp delivery through the official WhatsApp Cloud API (Meta).

Two ways to send:

* ``send_image``: a free-form image message with a caption. WhatsApp only
  allows this inside the 24-hour customer-service window (the recipient wrote
  to your number in the last 24 hours).
* ``send_template_image``: an approved message template with an IMAGE header.
  Required for scheduled, business-initiated reports outside that window.

Unofficial "WhatsApp gateway" services that drive a personal account are not
supported: they break WhatsApp's terms and the number can be banned.
"""
from __future__ import annotations

from pathlib import Path

import requests

GRAPH = "https://graph.facebook.com/v21.0"


class WhatsAppError(RuntimeError):
    pass


def _check(resp: requests.Response) -> dict:
    try:
        data = resp.json()
    except ValueError:
        data = {}
    if not resp.ok:
        err = data.get("error", {})
        raise WhatsAppError(f"WhatsApp API error {resp.status_code}: {err.get('message', resp.text[:200])}")
    return data


def upload_media(token: str, phone_number_id: str, image: str | Path, timeout: int = 60) -> str:
    with open(image, "rb") as fh:
        resp = requests.post(
            f"{GRAPH}/{phone_number_id}/media",
            headers={"Authorization": f"Bearer {token}"},
            data={"messaging_product": "whatsapp", "type": "image/png"},
            files={"file": (Path(image).name, fh, "image/png")},
            timeout=timeout,
        )
    return _check(resp)["id"]


def send_image(token: str, phone_number_id: str, to: str, media_id: str, caption: str, timeout: int = 30) -> dict:
    payload = {
        "messaging_product": "whatsapp",
        "to": to,
        "type": "image",
        "image": {"id": media_id, "caption": caption[:1024]},
    }
    resp = requests.post(f"{GRAPH}/{phone_number_id}/messages", headers={"Authorization": f"Bearer {token}"},
                         json=payload, timeout=timeout)
    return _check(resp)


def send_template_image(token: str, phone_number_id: str, to: str, media_id: str, template: str, lang: str,
                        body_params: list[str] | None = None, timeout: int = 30) -> dict:
    components = [{"type": "header", "parameters": [{"type": "image", "image": {"id": media_id}}]}]
    if body_params:
        components.append({"type": "body", "parameters": [{"type": "text", "text": p} for p in body_params]})
    payload = {
        "messaging_product": "whatsapp",
        "to": to,
        "type": "template",
        "template": {"name": template, "language": {"code": lang}, "components": components},
    }
    resp = requests.post(f"{GRAPH}/{phone_number_id}/messages", headers={"Authorization": f"Bearer {token}"},
                         json=payload, timeout=timeout)
    return _check(resp)
