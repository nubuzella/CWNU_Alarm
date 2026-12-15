"""국립창원대학교 공지사항 웹 크롤러."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Iterable
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

from src.config import BoardConfig, EXCLUDED_TITLE_KEYWORDS

SITE_ORIGIN = "https://www.changwon.ac.kr"

DEFAULT_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/131.0.0.0 Safari/537.36"
    )
}


@dataclass(frozen=True)
class NoticeSummaryItem:
    """게시판 목록에서 추출한 공지 요약 항목."""

    ntt_sn: str
    board: BoardConfig
    title: str
    url: str
    posted_date: str
    department: str = ""
    is_pinned: bool = False


@dataclass(frozen=True)
class NoticeDetail:
    """공지사항 상세 페이지에서 추출한 전체 정보."""

    ntt_sn: str
    board: BoardConfig
    title: str
    url: str
    posted_date: str
    department: str
    contact: str
    body: str
    attachments: tuple[str, ...] = field(default_factory=tuple)
    image_urls: tuple[str, ...] = field(default_factory=tuple)


def _clean_text(text: str) -> str:
    """연속 공백과 줄바꿈을 정리한다."""
    return re.sub(r"\s+", " ", text).strip()


def is_excluded_by_title(
    title: str,
    excluded_keywords: Iterable[str] = EXCLUDED_TITLE_KEYWORDS,
) -> bool:
    """학생과 무관한 행정/입찰/교직원 채용 공지인지 제목 키워드로 1차 판별한다."""
    normalized = title.lower()
    return any(keyword.lower() in normalized for keyword in excluded_keywords)


def parse_notice_list(
    html: str,
    board: BoardConfig,
    max_posts: int = 15,
) -> list[NoticeSummaryItem]:
    """공지사항 목록 HTML에서 게시글 목록을 파싱한다."""
    soup = BeautifulSoup(html, "html.parser")
    table = soup.select_one("table")
    if table is None:
        return []

    headers = [_clean_text(th.get_text()) for th in table.select("thead th")]
    dept_idx = headers.index("부서") if "부서" in headers else None
    date_idx = None
    for date_col in ("등록일", "작성일"):
        if date_col in headers:
            date_idx = headers.index(date_col)
            break

    items: list[NoticeSummaryItem] = []
    seen_ids: set[str] = set()

    for row in table.select("tbody tr"):
        link = row.select_one("a.nttInfoBtn[data-id]")
        if link is None:
            continue

        ntt_sn = (link.get("data-id") or "").strip()
        if not ntt_sn or ntt_sn in seen_ids:
            continue

        # 모바일용 숨김 '공지' 배지가 <a> 안에 포함될 수 있어 제거 후 텍스트 추출
        link_clone = BeautifulSoup(str(link), "html.parser")
        for badge in link_clone.select("b, span.badge"):
            badge.decompose()
        title = _clean_text(link_clone.get_text())
        if not title:
            continue

        cells = row.select("td")
        first_cell_text = _clean_text(cells[0].get_text()) if cells else ""
        is_pinned = not first_cell_text.isdigit()

        department = ""
        if dept_idx is not None and dept_idx < len(cells):
            department = _clean_text(cells[dept_idx].get_text())

        posted_date = ""
        if date_idx is not None and date_idx < len(cells):
            posted_date = _clean_text(cells[date_idx].get_text())

        seen_ids.add(ntt_sn)
        items.append(
            NoticeSummaryItem(
                ntt_sn=ntt_sn,
                board=board,
                title=title,
                url=board.info_url_template.format(ntt_sn=ntt_sn),
                posted_date=posted_date,
                department=department,
                is_pinned=is_pinned,
            )
        )

        if len(items) >= max_posts:
            break

    return items


def parse_notice_detail(html: str, item: NoticeSummaryItem) -> NoticeDetail:
    """공지사항 상세 HTML에서 본문, 메타데이터, 첨부파일명, 이미지 URL을 추출한다."""
    soup = BeautifulSoup(html, "html.parser")

    department = item.department
    posted_date = item.posted_date
    contact = ""

    meta_table = soup.select_one("div.BD_table table") or soup.select_one("table")
    if meta_table is not None:
        for th in meta_table.select("th"):
            label = _clean_text(th.get_text())
            td = th.find_next_sibling("td")
            if td is None:
                continue
            value = _clean_text(td.get_text())
            if label == "부서" and value:
                department = value
            elif label in {"등록일", "작성일"} and value:
                posted_date = value
            elif label == "연락처" and value:
                contact = value

    # 첨부파일명 추출 ("(다운로드 : N회)" 문구 제거)
    attachments: list[str] = []
    for a_tag in soup.select('a[href*="nttFileDownload.do"]'):
        a_clone = BeautifulSoup(str(a_tag), "html.parser")
        for strong in a_clone.select("strong"):
            strong.decompose()
        filename = _clean_text(a_clone.get_text())
        if filename and filename not in attachments:
            attachments.append(filename)

    # 본문 및 본문 내 포스터 이미지 URL 추출 (.ntt_cn)
    body = ""
    image_urls: list[str] = []
    cn_box = soup.select_one("div.ntt_cn") or soup.select_one("td.ntt_cn")
    if cn_box is not None:
        lines = [
            _clean_text(line)
            for line in cn_box.get_text("\n").splitlines()
        ]
        non_empty_lines = [line for line in lines if line]
        body = "\n".join(non_empty_lines)

        for img in cn_box.select("img[src]"):
            src = (img.get("src") or "").strip()
            if not src or src.startswith("data:"):
                continue
            full_img_url = urljoin(SITE_ORIGIN, src)
            if full_img_url.startswith("http") and full_img_url not in image_urls:
                image_urls.append(full_img_url)

    return NoticeDetail(
        ntt_sn=item.ntt_sn,
        board=item.board,
        title=item.title,
        url=item.url,
        posted_date=posted_date,
        department=department,
        contact=contact,
        body=body,
        attachments=tuple(attachments),
        image_urls=tuple(image_urls),
    )


class ChangwonNoticeScraper:
    """국립창원대학교 공지사항 수집 클라이언트."""

    def __init__(self, timeout_sec: float = 15.0) -> None:
        self.timeout_sec = timeout_sec
        self.session = requests.Session()
        self.session.headers.update(DEFAULT_HEADERS)

    def fetch_board_notices(
        self,
        board: BoardConfig,
        max_posts: int = 15,
    ) -> list[NoticeSummaryItem]:
        response = self.session.get(board.list_url, timeout=self.timeout_sec)
        response.raise_for_status()
        response.encoding = response.apparent_encoding or "utf-8"
        return parse_notice_list(response.text, board=board, max_posts=max_posts)

    def fetch_notice_detail(self, item: NoticeSummaryItem) -> NoticeDetail:
        response = self.session.get(item.url, timeout=self.timeout_sec)
        response.raise_for_status()
        response.encoding = response.apparent_encoding or "utf-8"
        return parse_notice_detail(response.text, item=item)
