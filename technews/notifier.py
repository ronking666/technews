import base64
import hashlib
import hmac
import time
from collections.abc import Callable
from typing import Any

import requests

from technews.config import REQUEST_TIMEOUT

FEISHU_MAX_CONTENT_BYTES = 16_000  # 预留 JSON 包装空间，避免超过 20 KB 请求体上限


class NotificationError(RuntimeError):
    """A credential-safe notification failure."""


def _gen_feishu_sign(timestamp: str, secret: str) -> str:
    string_to_sign = f"{timestamp}\n{secret}"
    hmac_code = hmac.new(
        string_to_sign.encode("utf-8"),
        digestmod=hashlib.sha256,
    ).digest()
    return base64.b64encode(hmac_code).decode("utf-8")


def _truncate_utf8(text: str, max_bytes: int) -> str:
    encoded = text.encode("utf-8")
    if len(encoded) <= max_bytes:
        return text
    suffix = "\n\n> ⚠️ 内容较长，已截断部分条目。"
    limit = max_bytes - len(suffix.encode("utf-8"))
    return encoded[:limit].decode("utf-8", errors="ignore").rstrip() + suffix


def send_to_feishu(
    webhook_url: str,
    title: str,
    content: str,
    secret: str = "",
    template: str = "blue",
    post: Callable[..., Any] = requests.post,
) -> None:
    """Send one Feishu interactive card message or raise a credential-safe error."""
    if not webhook_url or not webhook_url.strip():
        raise NotificationError("FEISHU_WEBHOOK_URL is missing")

    payload: dict[str, Any] = {
        "msg_type": "interactive",
        "card": {
            "schema": "2.0",
            "config": {"wide_screen_mode": True},
            "header": {
                "title": {"tag": "plain_text", "content": title},
                "template": template,  # 科技早报可用 blue，财经早报可用 wathet / orange
            },
            "body": {
                "elements": [
                    {
                        "tag": "markdown",
                        "content": _truncate_utf8(content, FEISHU_MAX_CONTENT_BYTES),
                    }
                ]
            },
        },
    }

    if secret and secret.strip():
        timestamp = str(int(time.time()))
        payload["timestamp"] = timestamp
        payload["sign"] = _gen_feishu_sign(timestamp, secret.strip())

    try:
        response = post(
            webhook_url.strip(),
            json=payload,
            timeout=REQUEST_TIMEOUT,
        )
        response.raise_for_status()
        result = response.json()
    except (requests.RequestException, ValueError):
        raise NotificationError("Feishu webhook request failed") from None

    # 飞书成功时返回 {"code": 0, ...} 或 {"StatusCode": 0, ...}
    if not isinstance(result, dict):
        raise NotificationError("Feishu returned invalid response")
    code = result.get("code", result.get("StatusCode"))
    if code != 0:
        raise NotificationError(f"Feishu rejected the message (code={code})")
