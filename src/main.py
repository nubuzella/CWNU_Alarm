"""창원대 공지 크롤링 -> AI 선별/요약 -> 디스코드 웹후크 전송 실행 진입점."""

from __future__ import annotations

import argparse
import logging
import sys
import time
from collections import deque

from src.config import BOARDS, BoardConfig, Settings
from src.discord_webhook import DiscordWebhookSender, build_discord_payload
from src.scraper import ChangwonNoticeScraper, NoticeSummaryItem, is_excluded_by_title
from src.storage import NoticeStateStore
from src.summarizer import GeminiNoticeSummarizer, QuotaExceededError

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
logger = logging.getLogger("cwnu_webhook")


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="창원대학교 & 컴퓨터공학과 학생 유용 공지 AI 요약 & 디스코드 웹후크 봇"
    )
    parser.add_argument(
        "--seed",
        action="store_true",
        help="현재 공지 목록을 전송 없이 처리 완료 상태로 초기 저장합니다.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="디스코드로 실제 전송하지 않고 콘솔에만 결과를 출력합니다.",
    )
    parser.add_argument(
        "--board",
        type=str,
        default="",
        help=(
            "특정 게시판 key만 실행합니다 "
            f"(사용 가능: {', '.join(b.key for b in BOARDS)})."
        ),
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=0,
        help="이번 실행에서 Gemini AI 호출 최대 개수를 지정합니다 (0이면 환경변수 사용).",
    )
    parser.add_argument(
        "--ignore-state",
        action="store_true",
        help="sent_notices.json의 기존 처리 기록을 무시하고 최신 공지로 테스트 실행합니다.",
    )
    return parser.parse_args(argv)


def select_boards(board_key: str) -> list[BoardConfig]:
    if not board_key:
        return BOARDS
    matched = [b for b in BOARDS if b.key == board_key]
    if not matched:
        valid = ", ".join(b.key for b in BOARDS)
        raise ValueError(f"알 수 없는 게시판 key '{board_key}'. 사용 가능: {valid}")
    return matched


def _ntt_sort_key(item: NoticeSummaryItem) -> int:
    return int(item.ntt_sn) if item.ntt_sn.isdigit() else 0


def pick_round_robin_candidates(
    per_board_items: list[list[NoticeSummaryItem]],
    limit: int,
) -> list[NoticeSummaryItem]:
    """각 게시판이 고르게 처리되도록 라운드 로빈으로 최신 공지를 최대 limit개 선택한다."""
    queues = [
        deque(sorted(items, key=_ntt_sort_key, reverse=True))
        for items in per_board_items
        if items
    ]
    selected: list[NoticeSummaryItem] = []

    while queues and len(selected) < limit:
        next_queues: list[deque[NoticeSummaryItem]] = []
        for q in queues:
            if len(selected) >= limit:
                break
            selected.append(q.popleft())
            if q:
                next_queues.append(q)
        queues = next_queues

    # 디스코드에 시간순(오래된 글 -> 최신 글)으로 올라오도록 정렬
    return sorted(selected, key=_ntt_sort_key)


def run(args: argparse.Namespace) -> int:
    if args.limit < 0:
        raise ValueError("--limit 값은 0 이상이어야 합니다.")

    settings = Settings.from_env()
    boards = select_boards(args.board)
    seed_mode = args.seed or settings.seed_only
    max_ai_calls = args.limit if args.limit > 0 else settings.max_ai_calls_per_run

    scraper = ChangwonNoticeScraper()
    store = NoticeStateStore()

    summarizer = None
    sender = None
    if not seed_mode:
        if not args.dry_run:
            sender = DiscordWebhookSender(webhook_url=settings.discord_webhook_url)
        summarizer = GeminiNoticeSummarizer(
            api_key=settings.gemini_api_key,
            model=settings.gemini_model,
            vertexai=settings.gemini_use_vertexai,
        )

    ai_calls = 0
    sent_count = 0
    skipped_count = 0

    try:
        per_board_candidates: list[list[NoticeSummaryItem]] = []
        seen_in_run: set[str] = set()

        for board in boards:
            logger.info("[%s] 게시판 조회 중...", board.name)
            try:
                items = scraper.fetch_board_notices(
                    board, max_posts=settings.max_posts_per_board
                )
            except Exception as exc:
                logger.warning("[%s] 목록 조회 실패: %s", board.name, exc)
                continue

            board_candidates: list[NoticeSummaryItem] = []
            for item in items:
                if item.ntt_sn in seen_in_run:
                    continue
                if not args.ignore_state and store.is_processed(item.ntt_sn):
                    continue
                seen_in_run.add(item.ntt_sn)

                if seed_mode:
                    store.mark_processed(item.ntt_sn, board.name, item.title, "seeded")
                    skipped_count += 1
                    continue

                if is_excluded_by_title(item.title):
                    logger.info("키워드 제외: [%s] %s", board.name, item.title)
                    store.mark_processed(item.ntt_sn, board.name, item.title, "excluded_keyword")
                    skipped_count += 1
                    continue

                board_candidates.append(item)

            if board_candidates:
                logger.info("[%s] AI 검토 대상 %d건", board.name, len(board_candidates))
                per_board_candidates.append(board_candidates)

        if seed_mode:
            return 0

        targets = pick_round_robin_candidates(per_board_candidates, max_ai_calls)
        total_pending = sum(len(c) for c in per_board_candidates)
        if total_pending == 0:
            logger.info(
                "처리할 새 공지가 없습니다. 이미 시드된 공지로 테스트하려면 --ignore-state 옵션을 붙여 실행하세요."
            )
            return 0
        if total_pending > len(targets):
            logger.info(
                "총 %d건 중 이번 실행 한도(%d건)만 처리하고 나머지는 다음 실행으로 넘깁니다.",
                total_pending,
                len(targets),
            )

        for item in targets:
            try:
                detail = scraper.fetch_notice_detail(item)
            except Exception as exc:
                logger.warning("상세 조회 실패 (%s): %s", item.url, exc)
                continue

            if ai_calls > 0 and settings.ai_request_delay_sec > 0:
                time.sleep(settings.ai_request_delay_sec)

            try:
                assert summarizer is not None
                analysis = summarizer.analyze(detail)
                ai_calls += 1
            except QuotaExceededError as exc:
                logger.warning("%s — 다음 스케줄 실행에서 이어서 처리합니다.", exc)
                break
            except Exception as exc:
                logger.error("AI 분석 실패 (%s): %s", item.title, exc)
                continue

            if not analysis.is_helpful_for_students:
                logger.info("AI 비추천 제외: [%s] %s (사유: %s)", item.board.name, item.title, analysis.reason)
                store.mark_processed(item.ntt_sn, item.board.name, item.title, "filtered_out_ai")
                skipped_count += 1
                continue

            if args.dry_run:
                payload = build_discord_payload(detail, analysis)
                embed = payload["embeds"][0]
                logger.info(
                    "[DRY-RUN] 전송 예정:\n제목: %s\n링크: %s\n내용:\n%s",
                    embed["title"],
                    embed["url"],
                    embed["description"],
                )
                sent_count += 1
            else:
                try:
                    assert sender is not None
                    sender.send(detail, analysis)
                    store.mark_processed(item.ntt_sn, item.board.name, item.title, "sent")
                    sent_count += 1
                    logger.info("디스코드 전송 완료: [%s] %s", item.board.name, item.title)
                    time.sleep(0.5)
                except Exception as exc:
                    logger.error("디스코드 전송 실패 (%s): %s", item.title, exc)
    finally:
        store.save()
        logger.info(
            "실행 완료 — 전송: %d건, 제외/시드: %d건, AI 호출: %d회",
            sent_count,
            skipped_count,
            ai_calls,
        )

    return 0


if __name__ == "__main__":
    sys.exit(run(parse_args()))
