"""애플리케이션 설정 및 창원대학교 공지 게시판 정의."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
STATE_FILE = DATA_DIR / "sent_notices.json"


@dataclass(frozen=True)
class BoardConfig:
    """크롤링 대상 게시판 설정."""

    key: str
    name: str
    list_url: str
    info_url_template: str
    color: int  # Discord Embed 색상 (RGB int)
    is_cs_board: bool = False  # 컴퓨터공학과 전용 게시판 여부


# 국립창원대학교 전체 공개 게시판 + 컴퓨터공학과 전용 게시판 (로그인 불필요)
BOARDS: list[BoardConfig] = [
    # --- 컴퓨터공학과 게시판 (우선순위 상단) ---
    BoardConfig(
        key="ce_haksa",
        name="컴공 학사공지",
        list_url="https://www.changwon.ac.kr/ce/na/ntt/selectNttList.do?mi=18623&bbsId=2187",
        info_url_template="https://www.changwon.ac.kr/ce/na/ntt/selectNttInfo.do?mi=18623&bbsId=2187&nttSn={ntt_sn}",
        color=0x00B894,  # 에메랄드
        is_cs_board=True,
    ),
    BoardConfig(
        key="ce_notice",
        name="컴공 학과공지",
        list_url="https://www.changwon.ac.kr/ce/na/ntt/selectNttList.do?mi=18624&bbsId=7294",
        info_url_template="https://www.changwon.ac.kr/ce/na/ntt/selectNttInfo.do?mi=18624&bbsId=7294&nttSn={ntt_sn}",
        color=0x0984E3,  # 블루
        is_cs_board=True,
    ),
    BoardConfig(
        key="ce_scholarship",
        name="컴공 장학공지",
        list_url="https://www.changwon.ac.kr/ce/na/ntt/selectNttList.do?mi=18627&bbsId=7297",
        info_url_template="https://www.changwon.ac.kr/ce/na/ntt/selectNttInfo.do?mi=18627&bbsId=7297&nttSn={ntt_sn}",
        color=0xFDCB6E,  # 옐로우
        is_cs_board=True,
    ),
    BoardConfig(
        key="ce_activity",
        name="컴공 대외활동",
        list_url="https://www.changwon.ac.kr/ce/na/ntt/selectNttList.do?mi=18628&bbsId=7298",
        info_url_template="https://www.changwon.ac.kr/ce/na/ntt/selectNttInfo.do?mi=18628&bbsId=7298&nttSn={ntt_sn}",
        color=0x6C5CE7,  # 퍼플
        is_cs_board=True,
    ),
    BoardConfig(
        key="ce_career",
        name="컴공 취업정보",
        list_url="https://www.changwon.ac.kr/ce/na/ntt/selectNttList.do?mi=18630&bbsId=2192",
        info_url_template="https://www.changwon.ac.kr/ce/na/ntt/selectNttInfo.do?mi=18630&bbsId=2192&nttSn={ntt_sn}",
        color=0xE17055,  # 코랄
        is_cs_board=True,
    ),
    # --- 창원대학교 전체 공지 게시판 ---
    BoardConfig(
        key="notice",
        name="공지사항",
        list_url="https://www.changwon.ac.kr/kor/na/ntt/selectNttList.do?mi=10177&bbsId=2932",
        info_url_template="https://www.changwon.ac.kr/kor/na/ntt/selectNttInfo.do?mi=10177&bbsId=2932&nttSn={ntt_sn}",
        color=0x3498DB,
    ),
    BoardConfig(
        key="haksa",
        name="학사안내",
        list_url="https://www.changwon.ac.kr/kor/na/ntt/selectNttList.do?mi=11605&bbsId=3120",
        info_url_template="https://www.changwon.ac.kr/kor/na/ntt/selectNttInfo.do?mi=11605&bbsId=3120&nttSn={ntt_sn}",
        color=0x2ECC71,
    ),
    BoardConfig(
        key="scholarship",
        name="장학안내",
        list_url="https://www.changwon.ac.kr/kor/na/ntt/selectNttList.do?mi=16478&bbsId=5849",
        info_url_template="https://www.changwon.ac.kr/kor/na/ntt/selectNttInfo.do?mi=16478&bbsId=5849&nttSn={ntt_sn}",
        color=0xF1C40F,
    ),
    BoardConfig(
        key="tuition",
        name="등록안내",
        list_url="https://www.changwon.ac.kr/kor/na/ntt/selectNttList.do?mi=16479&bbsId=6253",
        info_url_template="https://www.changwon.ac.kr/kor/na/ntt/selectNttInfo.do?mi=16479&bbsId=6253&nttSn={ntt_sn}",
        color=0xE67E22,
    ),
    BoardConfig(
        key="recruit",
        name="채용모집",
        list_url="https://www.changwon.ac.kr/kor/na/ntt/selectNttList.do?mi=10179&bbsId=2933",
        info_url_template="https://www.changwon.ac.kr/kor/na/ntt/selectNttInfo.do?mi=10179&bbsId=2933&nttSn={ntt_sn}",
        color=0x9B59B6,
    ),
    BoardConfig(
        key="event",
        name="행사",
        list_url="https://www.changwon.ac.kr/portal/na/ntt/selectNttList.do?mi=13536&bbsId=4362",
        info_url_template="https://www.changwon.ac.kr/portal/na/ntt/selectNttInfo.do?mi=13536&bbsId=4362&nttSn={ntt_sn}",
        color=0x1ABC9C,
    ),
]

# AI 호출 전 1차로 걸러낼 비학생용 키워드 (제목 기준)
EXCLUDED_TITLE_KEYWORDS: tuple[str, ...] = (
    "입찰",
    "수의계약",
    "용역",
    "물품구매",
    "교원 초빙",
    "전임교원",
    "연구교수",
    "객원교수",
    "강사 채용",
    "조교 채용",
    "직원 채용",
    "행정직원",
    "기간제 근로자 채용",
    "청소용역",
    "시설공사",
    "보안 업데이트 권고",
)


@dataclass(frozen=True)
class Settings:
    """런타임 환경 변수 설정."""

    discord_webhook_url: str
    gemini_api_key: str
    gemini_model: str
    gemini_use_vertexai: bool
    max_ai_calls_per_run: int
    ai_request_delay_sec: float
    max_posts_per_board: int
    seed_only: bool

    @classmethod
    def from_env(cls) -> "Settings":
        return cls(
            discord_webhook_url=os.getenv("DISCORD_WEBHOOK_URL", "").strip(),
            gemini_api_key=os.getenv("GEMINI_API_KEY", "").strip(),
            gemini_model=os.getenv("GEMINI_MODEL", "gemini-2.5-flash").strip() or "gemini-2.5-flash",
            gemini_use_vertexai=os.getenv("GEMINI_USE_VERTEXAI", "false").strip().lower() in {"1", "true", "yes", "y"},
            max_ai_calls_per_run=int(os.getenv("MAX_AI_CALLS_PER_RUN", "10")),
            ai_request_delay_sec=float(os.getenv("AI_REQUEST_DELAY_SEC", "4.0")),
            max_posts_per_board=int(os.getenv("MAX_POSTS_PER_BOARD", "15")),
            seed_only=os.getenv("SEED_ONLY", "false").strip().lower() in {"1", "true", "yes", "y"},
        )
