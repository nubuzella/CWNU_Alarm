"""크롤러, 저장소, Discord Embed 빌더, AI 필터링, 라운드 로빈 선택 단위 테스트."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock

from src.config import BOARDS
from src.discord_webhook import DiscordWebhookSender, build_discord_payload
from src.main import pick_round_robin_candidates
from src.scraper import (
    NoticeDetail,
    NoticeSummaryItem,
    is_excluded_by_title,
    parse_notice_detail,
    parse_notice_list,
)
from src.storage import NoticeStateStore
from src.summarizer import GeminiNoticeSummarizer, NoticeAnalysis


SAMPLE_LIST_HTML = """
<table>
  <thead>
    <tr>
      <th>번호</th><th>제목</th><th>부서</th><th>등록일</th><th>조회수</th><th>첨부</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td><b class="btn_S btn_red BD_tm_none">공지</b></td>
      <td class="ta_l bbs_tit">
        <a href="javascript:" data-id="1445723" class="nttInfoBtn">
          <b class="btn_S btn_red BD_mb_inline mgr5">공지</b>2027년 1학기 국가근로장학금 학생 신청 안내
        </a>
      </td>
      <td>학생과</td>
      <td>2026. 11. 23</td>
      <td>1066</td>
      <td></td>
    </tr>
    <tr>
      <td>8338</td>
      <td class="ta_l bbs_tit">
        <a href="javascript:" data-id="1449310" class="nttInfoBtn">
          캠퍼스 방수공사 입찰 공고
        </a>
      </td>
      <td>시설과</td>
      <td>2026. 12. 14</td>
      <td>31</td>
      <td></td>
    </tr>
  </tbody>
</table>
"""

SAMPLE_DETAIL_HTML = """
<div class="BD_table">
  <table>
    <tbody>
      <tr><th scope="col" colspan="4" class="title">2027년 1학기 국가근로장학금 학생 신청 안내</th></tr>
      <tr><th>게시자</th><td>김**</td><th>등록일</th><td>2026. 11. 23 10:00</td></tr>
      <tr><th>부서</th><td colspan="3">학생과</td></tr>
      <tr><th>연락처</th><td colspan="3">055-213-0000</td></tr>
      <tr>
        <th>첨부</th>
        <td colspan="3">
          <a href="/common/nttFileDownload.do?fileKey=abc">국가근로장학금_매뉴얼.pdf <strong>(다운로드 : 12회)</strong></a>
        </td>
      </tr>
    </tbody>
  </table>
</div>
<div class="ntt_cn">
  <p>1. 신청기간: 2026. 11. 24.(화) ~ 2027. 1. 8.(목) 18:00</p>
  <p>2. 신청방법: 한국장학재단 홈페이지 신청</p>
</div>
"""

SAMPLE_POSTER_DETAIL_HTML = """
<div class="BD_table">
  <table>
    <tbody>
      <tr><th>등록일</th><td>2026. 11. 27 09:00</td></tr>
    </tbody>
  </table>
</div>
<div class="ntt_cn">
  <p><img src="/upload/editor/20261127/IMG_091628.png" alt="포스터"></p>
</div>
"""


class BotTests(unittest.TestCase):
    def test_parse_notice_list_and_title_exclusion(self) -> None:
        board = BOARDS[5]  # 전체 공지사항
        items = parse_notice_list(SAMPLE_LIST_HTML, board=board, max_posts=10)
        self.assertEqual(len(items), 2)

        first = items[0]
        self.assertEqual(first.ntt_sn, "1445723")
        self.assertEqual(first.title, "2027년 1학기 국가근로장학금 학생 신청 안내")
        self.assertTrue(first.is_pinned)
        self.assertEqual(first.department, "학생과")
        self.assertIn("nttSn=1445723", first.url)
        self.assertFalse(is_excluded_by_title(first.title))

        second = items[1]
        self.assertFalse(second.is_pinned)
        self.assertTrue(is_excluded_by_title(second.title))

    def test_parse_notice_detail_extracts_body_attachments_and_images(self) -> None:
        board = BOARDS[0]
        item = NoticeSummaryItem(
            ntt_sn="1445723",
            board=board,
            title="2027년 1학기 국가근로장학금 학생 신청 안내",
            url=board.info_url_template.format(ntt_sn="1445723"),
            posted_date="2026. 11. 23",
        )
        detail = parse_notice_detail(SAMPLE_DETAIL_HTML, item)
        self.assertEqual(detail.department, "학생과")
        self.assertEqual(detail.contact, "055-213-0000")
        self.assertIn("한국장학재단 홈페이지 신청", detail.body)
        self.assertEqual(detail.attachments, ("국가근로장학금_매뉴얼.pdf",))

        poster_detail = parse_notice_detail(SAMPLE_POSTER_DETAIL_HTML, item)
        self.assertEqual(poster_detail.body, "")
        self.assertEqual(
            poster_detail.image_urls,
            ("https://www.changwon.ac.kr/upload/editor/20261127/IMG_091628.png",),
        )

    def test_build_discord_payload_cs_badge_and_poster_image(self) -> None:
        board = BOARDS[3]  # ce_activity
        detail = NoticeDetail(
            ntt_sn="1446471",
            board=board,
            title="2027년도 상반기 채용연계형 SW 풀스택 개발자 양성과정",
            url=board.info_url_template.format(ntt_sn="1446471"),
            posted_date="2026. 11. 27",
            department="컴퓨터공학과",
            contact="",
            body="",
            attachments=(),
            image_urls=("https://www.changwon.ac.kr/upload/editor/20261127/IMG_091628.png",),
        )
        analysis = NoticeAnalysis(
            is_helpful_for_students=True,
            is_cs_recommended=True,
            category="SW/대외활동",
            target_audience="컴퓨터공학과 재학생 및 졸업예정자",
            deadline="본문 포스터 확인",
            summary_bullets=["채용연계형 SW 풀스택 개발자 양성과정 모집 공지입니다."],
            reason="컴공과 취업/개발 역량 강화 과정",
        )
        payload = build_discord_payload(detail, analysis)
        embed = payload["embeds"][0]
        self.assertTrue(embed["title"].startswith("💻 [컴공 추천] [SW/대외활동]"))
        self.assertEqual(embed["url"], detail.url)
        self.assertIn(detail.url, embed["description"])
        self.assertEqual(
            embed["image"]["url"],
            "https://www.changwon.ac.kr/upload/editor/20261127/IMG_091628.png",
        )

    def test_round_robin_prevents_board_starvation(self) -> None:
        ce_board = BOARDS[0]
        uni_board = BOARDS[5]
        ce_items = [
            NoticeSummaryItem("100", ce_board, "컴공1", "u1", "2026.12.14"),
            NoticeSummaryItem("105", ce_board, "컴공2", "u2", "2026.12.15"),
        ]
        uni_items = [
            NoticeSummaryItem("200", uni_board, "전체1", "u3", "2026.12.14"),
            NoticeSummaryItem("201", uni_board, "전체2", "u4", "2026.12.14"),
            NoticeSummaryItem("202", uni_board, "전체3", "u5", "2026.12.15"),
        ]
        picked = pick_round_robin_candidates([ce_items, uni_items], limit=2)
        picked_ids = {item.ntt_sn for item in picked}
        self.assertEqual(picked_ids, {"105", "202"})
        self.assertEqual([item.ntt_sn for item in picked], ["105", "202"])

    def test_placeholder_webhook_rejected(self) -> None:
        with self.assertRaises(ValueError):
            DiscordWebhookSender("https://discord.com/api/webhooks/YOUR_WEBHOOK_ID/YOUR_WEBHOOK_TOKEN")

    def test_state_store_persistence(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            state_path = Path(tmp) / "sent_notices.json"
            store = NoticeStateStore(path=state_path)
            self.assertFalse(store.is_processed("1445723"))

            store.mark_processed("1445723", "장학안내", "테스트 공지", "sent")
            store.save()

            reloaded = NoticeStateStore(path=state_path)
            self.assertTrue(reloaded.is_processed("1445723"))

    def test_summarizer_with_mock_client(self) -> None:
        expected = NoticeAnalysis(
            is_helpful_for_students=True,
            is_cs_recommended=True,
            category="컴공/전공",
            target_audience="컴퓨터공학과 재학생",
            deadline="2026. 12. 30.",
            summary_bullets=["캡스톤디자인 및 봉림소프트웨어대전 안내입니다."],
            reason="컴공과 필수 전공 행사",
        )
        mock_client = MagicMock()
        mock_response = MagicMock()
        mock_response.parsed = expected
        mock_client.models.generate_content.return_value = mock_response

        summarizer = GeminiNoticeSummarizer(api_key="dummy", client=mock_client)
        detail = NoticeDetail(
            ntt_sn="999",
            board=BOARDS[1],
            title="캡스톤디자인 이수 및 봉소전 참여 안내",
            url="https://example.com",
            posted_date="2026. 12. 15",
            department="컴퓨터공학과",
            contact="",
            body="캡스톤디자인 이수 안내",
        )
        result = summarizer.analyze(detail)
        self.assertTrue(result.is_helpful_for_students)
        self.assertTrue(result.is_cs_recommended)
        self.assertEqual(result.category, "컴공/전공")


if __name__ == "__main__":
    unittest.main()
