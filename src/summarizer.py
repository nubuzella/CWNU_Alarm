"""Gemini API 무료 티어를 활용해 학생 유용성 및 컴공과 맞춤 필터링/요약을 수행하는 모듈."""

from __future__ import annotations

import json
import time
from typing import Optional

from google import genai
from google.genai import errors as genai_errors
from google.genai import types
from pydantic import BaseModel, Field

from src.scraper import NoticeDetail

MAX_BODY_CHARS = 3500

SYSTEM_INSTRUCTION = """당신은 국립창원대학교 재학생, 특히 컴퓨터공학과 학생을 위한 공지사항 큐레이터입니다.
입력된 공지사항을 읽고 다음 기준에 따라 정확히 판단하세요.

1. 학생에게 도움이 되는 공지인지(is_helpful_for_students):
   - True:
     * 창원대 재학생(학부생) 전반에게 실질적으로 도움이 되거나 필수로 알아야 하는 공지
       (장학금, 등록금, 수강신청/계절학기/학사일정, 졸업, 생활관/기숙사, 학생 복지, 주요 행사/특강, 비교과)
     * 또는 컴퓨터공학과 학생에게 유용한 학과 공지 및 IT/SW/AI 관련 공지
       (컴공과 학사·학과·장학·졸업·캡스톤디자인·봉림소프트웨어대전, SW중심대학/앵커사업단/PBL 프로그램, 코딩·개발·AI·데이터·보안·클라우드 특강/부트캠프/해커톤/공모전, IT·개발 직군 인턴/현장실습/채용 설명회 등)
   - False:
     * 물품/공사 입찰, 수의계약, 교원/연구교수/강사/행정직원 채용 공고
     * 내부 행정 공문, 시설/장비 단순 관리, 학생과 무관한 단순 서버/보안 패치 권고
     * 컴퓨터공학과 및 일반 학부생과 전혀 관련 없는 타 단과대/타 전공 전용 행정 안내
   - 주의: 본문이 이미지 포스터라서 텍스트가 거의 없더라도 게시판명, 제목, 첨부파일명으로 유용성을 판단하세요.

2. 컴퓨터공학과 관련 여부(is_cs_recommended):
   - True: 컴퓨터공학과 전용 게시판의 유의미한 공지이거나, SW·AI·IT·개발·데이터·보안·해커톤·코딩·공학계열 취업/비교과 등 컴공과 학생에게 특히 도움이 되는 공지.
   - False: 일반 장학금, 일반 학사일정 등 전교생 공통 공지.

3. 요약(summary_bullets):
   - 핵심만 2~3줄의 간결한 한국어 문장으로 정리하세요.
   - 본문에 없는 내용을 지어내지 마세요. 텍스트가 부족하면 "자세한 내용은 원문 링크 및 첨부파일을 확인하세요."라고 적으세요.
"""


class NoticeAnalysis(BaseModel):
    """Gemini 구조화 출력 스키마."""

    is_helpful_for_students: bool = Field(
        description="창원대 재학생 또는 컴퓨터공학과 학생에게 실질적으로 도움이 되는 공지 여부"
    )
    is_cs_recommended: bool = Field(
        description="컴퓨터공학과 학생에게 직접 관련되거나 특히 추천할 만한 공지 여부"
    )
    category: str = Field(
        description="분류 (예: 컴공/전공, SW/대외활동, 장학, 학사, 취업/진로, 공모전/행사, 등록/생활, 기타)"
    )
    target_audience: str = Field(
        description="주요 대상 (예: 컴퓨터공학과 재학생, 전체 학부생, 졸업예정자, 해당자)"
    )
    deadline: str = Field(
        description="신청/접수 마감일 또는 주요 일정 (명시되지 않았으면 '본문 확인')"
    )
    summary_bullets: list[str] = Field(
        description="핵심 내용 2~3개 불릿 요약 (각 항목은 불릿 기호 없이 깔끔한 한 문장)"
    )
    reason: str = Field(
        description="유용성 판단 근거 한 줄 설명"
    )


class QuotaExceededError(RuntimeError):
    """Gemini API 무료 티어 요청 제한(429) 초과 시 발생하는 예외."""


def _build_prompt(detail: NoticeDetail) -> str:
    body_snippet = (
        detail.body[:MAX_BODY_CHARS]
        if detail.body
        else "(본문 텍스트 없음 - 이미지 포스터 또는 첨부파일 위주 공지)"
    )
    attachments_text = ", ".join(detail.attachments) if detail.attachments else "없음"
    board_kind = "컴퓨터공학과 전용 게시판" if detail.board.is_cs_board else "창원대 전체 게시판"
    return (
        f"[게시판 구분] {board_kind}\n"
        f"[게시판명] {detail.board.name}\n"
        f"[제목] {detail.title}\n"
        f"[부서] {detail.department or '미기재'}\n"
        f"[게시일] {detail.posted_date or '미기재'}\n"
        f"[첨부파일] {attachments_text}\n"
        f"[이미지 포스터 포함 여부] {'있음' if detail.image_urls else '없음'}\n"
        f"[본문]\n{body_snippet}"
    )


def _is_rate_limit_error(exc: Exception) -> bool:
    if isinstance(exc, genai_errors.APIError):
        return exc.code == 429 or "RESOURCE_EXHAUSTED" in str(exc)
    msg = str(exc).upper()
    return "429" in msg or "RESOURCE_EXHAUSTED" in msg


def _is_auth_error(exc: Exception) -> bool:
    if isinstance(exc, genai_errors.APIError):
        return exc.code in (401, 403)
    msg = str(exc).upper()
    return "401" in msg or "UNAUTHENTICATED" in msg or "API_KEY_INVALID" in msg


class GeminiNoticeSummarizer:
    """Google GenAI SDK 기반 공지 분석/요약기."""

    def __init__(
        self,
        api_key: str,
        model: str = "gemini-2.5-flash",
        vertexai: bool = False,
        client: Optional[genai.Client] = None,
    ) -> None:
        if not api_key and client is None:
            raise ValueError("GEMINI_API_KEY가 설정되어 있지 않습니다.")
        self.model = model
        self.client = client or genai.Client(api_key=api_key, vertexai=vertexai)

    def analyze(self, detail: NoticeDetail, max_retries: int = 2) -> NoticeAnalysis:
        prompt = _build_prompt(detail)
        last_error: Optional[Exception] = None

        for attempt in range(max_retries + 1):
            try:
                response = self.client.models.generate_content(
                    model=self.model,
                    contents=prompt,
                    config=types.GenerateContentConfig(
                        system_instruction=SYSTEM_INSTRUCTION,
                        temperature=0.2,
                        response_mime_type="application/json",
                        response_schema=NoticeAnalysis,
                    ),
                )
                if response.parsed is not None and isinstance(response.parsed, NoticeAnalysis):
                    return response.parsed
                if not response.text:
                    raise ValueError("Gemini API가 빈 응답을 반환했습니다.")
                data = json.loads(response.text)
                return NoticeAnalysis.model_validate(data)
            except Exception as exc:
                last_error = exc
                if _is_auth_error(exc):
                    raise RuntimeError(
                        "GEMINI_API_KEY 인증에 실패했습니다(401/403). "
                        "AQ. 또는 AIza 형식 키 모두 지원되지만 현재 Google 서버가 이 키를 거부하고 있습니다. "
                        "1) Google AI Studio에서 키 전체('복사' 버튼)를 다시 복사했는지, "
                        "2) Google Cloud Console > 사용자 인증 정보에서 API 제한이 'Gemini API'가 아닌 "
                        "'Generative Language API'(또는 제한 없음)로 설정되어 있는지 확인하세요."
                    ) from exc
                if _is_rate_limit_error(exc):
                    if attempt < max_retries:
                        wait_sec = 10 * (attempt + 1)
                        time.sleep(wait_sec)
                        continue
                    raise QuotaExceededError(f"Gemini API 요청 제한 초과: {exc}") from exc
                if attempt < max_retries:
                    time.sleep(2 * (attempt + 1))
                    continue
                raise

        assert last_error is not None
        raise last_error
