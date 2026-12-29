import os
from collections.abc import Callable
from datetime import datetime

from technews.ai import SummaryError, configured_summary, prepend_summary
from technews.config import APP_TIMEZONE
from technews.market import (
    MarketResult,
    collect_configured_markets,
    render_market_report,
)
from technews.notifier import NotificationError, send_to_feishu


def _shanghai_time(now: datetime | None) -> datetime:
    if now is None:
        return datetime.now(APP_TIMEZONE)
    if now.tzinfo is None:
        return now.replace(tzinfo=APP_TIMEZONE)
    return now.astimezone(APP_TIMEZONE)


def run(
    webhook_url: str,
    now: datetime | None = None,
    session: requests.Session | None = None,
    notifier: Callable[[str, str, str], None] = send_to_feishu,
    results: tuple[NewsSourceResult, ...] | None = None,
    summarizer: Callable[[str, str], str | None] = configured_summary,
) -> int:
    if not webhook_url or not webhook_url.strip():
        print("错误：未配置 FEISHU_WEBHOOK_URL。")
        return 2
    # ... 中间抓取、渲染、AI 摘要逻辑保持不变 ...
    try:
        notifier(webhook_url, title, content)
    except NotificationError as error:
        print(f"推送失败：{error}")
        return 1
    # ...

    report_time = _shanghai_time(now)
    if results is None:
        results = collect_configured_markets()

    successful_markets = sum(result.error is None for result in results)
    content = render_market_report(results)
    try:
        summary = summarizer("finance", content)
    except SummaryError as error:
        print(f"AI 摘要已跳过：{error}")
        summary = None
    content = prepend_summary(content, summary)
    title = f"📊 每日财经与金属行情早报 ({report_time:%Y年%m月%d日})"

    try:
        notifier(sendkey, title, content)
    except NotificationError as error:
        print(f"推送失败：{error}")
        return 1

    if successful_markets == 0:
        print("所有财经行情均获取失败，已发送失败摘要。")
        return 1

    failed_markets = len(results) - successful_markets
    print(
        f"财经行情推送成功：{successful_markets} 个标的成功，{failed_markets} 个标的失败。"
    )
    return 0


def main() -> int:
    webhook_url = os.environ.get("FEISHU_WEBHOOK_URL", "")
    secret = os.environ.get("FEISHU_BOT_SECRET", "")
    return run(
        webhook_url,
        notifier=lambda url, t, c: send_to_feishu(url, t, c, secret=secret, template="blue"),
    )


if __name__ == "__main__":
    raise SystemExit(main())
