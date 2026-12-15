"""Discord Webhook으로 AI 요약 및 원문 링크를 전송하는 모듈."""

from __future__ import annotations

import time
import requests

from src.scraper import NoticeDetail
from src.summarizer import NoticeAnalysis


def _truncate(text: str, limit: int) -> str:
    if len(text) <= limit:
        return text
    return text[: limit - 1] + "…"


def build_discord_payload(detail: NoticeDetail, analysis: NoticeAnalysis) -> dict:
    """Discord Webhook Embed JSON 페이로드를 생성한다."""
    bullets = "\n".join(
        f"• {line.lstrip('•- ').strip()}" for line in analysis.summary_bullets[:4] if line.strip()
    )
    if not bullets:
        bullets = "• 자세한 내용은 아래 원문 링크를 확인해 주세요."

    description = (
        f"{bullets}\n\n"
        f"🔗 **[창원대 공지 원문 바로가기]({detail.url})**"
    )

    fields = [
        {"name": "🎯 대상", "value": _truncate(analysis.target_audience or "재학생", 1024), "inline": True},
        {"name": "⏰ 주요 일정/마감", "value": _truncate(analysis.deadline or "본문 확인", 1024), "inline": True},
        {"name": "🏢 담당 부서/게시판", "value": _truncate(detail.department or detail.board.name, 1024), "inline": True},
    ]

    if detail.attachments:
        attached_names = "\n".join(f"- {name}" for name in detail.attachments[:3])
        if len(detail.attachments) > 3:
            attached_names += f"\n- 외 {len(detail.attachments) - 3}건"
        fields.append(
            {"name": "📎 첨부파일", "value": _truncate(attached_names, 1024), "inline": False}
        )

    prefix = "💻 [컴공 추천] " if analysis.is_cs_recommended else ""
    embed_title = _truncate(f"{prefix}[{analysis.category}] {detail.title}", 256)
    footer_text = f"창원대 {detail.board.name}"
    if detail.posted_date:
        footer_text += f" · 등록일 {detail.posted_date}"

    embed: dict = {
        "title": embed_title,
        "url": detail.url,
        "description": _truncate(description, 4096),
        "color": detail.board.color,
        "fields": fields,
        "footer": {"text": _truncate(footer_text, 2048)},
    }

    # 본문 텍스트가 짧고 포스터 이미지가 포함된 경우 Embed 하단에 이미지 미리보기 첨부
    if detail.image_urls and len(detail.body) < 200:
        embed["image"] = {"url": detail.image_urls[0]}

    return {
        "username": "창원대 공지 알리미",
        "embeds": [embed],
    }


class DiscordWebhookSender:
    """Discord Webhook HTTP 전송 클라이언트."""

    def __init__(self, webhook_url: str, timeout_sec: float = 10.0) -> None:
        if not webhook_url or "YOUR_WEBHOOK_ID" in webhook_url:
            raise ValueError(
                "DISCORD_WEBHOOK_URL이 설정되지 않았거나 예시 값 그대로입니다. .env 또는 GitHub Secrets를 확인하세요."
            )
        self.webhook_url = webhook_url
        self.timeout_sec = timeout_sec

    def send(self, detail: NoticeDetail, analysis: NoticeAnalysis) -> None:
        payload = build_discord_payload(detail, analysis)

        for attempt in range(3):
            response = requests.post(
                self.webhook_url,
                json=payload,
                timeout=self.timeout_sec,
            )
            if response.status_code == 429:
                retry_after = float(response.json().get("retry_after", 2.0))
                time.sleep(min(retry_after + 0.5, 10.0))
                continue
            response.raise_for_status()
            return

        raise RuntimeError("Discord Webhook 전송 재시도 횟수를 초과했습니다.")
