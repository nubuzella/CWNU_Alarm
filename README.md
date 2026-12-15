# 창원대학교 학생 공지 AI 요약 디스코드 웹후크 봇

국립창원대학교 공개 게시판(`공지사항`, `학사안내`, `장학안내`, `등록안내`, `채용모집`, `행사`)을 주기적으로 확인해 **학생에게 도움이 되는 공지만 AI로 2~3줄 요약**하고, **원문 링크와 마감일**을 함께 디스코드 웹후크로 전송하는 봇입니다.

## 주요 기능

- **로그인 불필요 공개 게시판 수집**: `www.changwon.ac.kr`의 주요 6개 게시판 자동 크롤링
- **2단계 필터링 (API 무료 티어 절약)**:
  1. 키워드 1차 필터링 (`입찰`, `수의계약`, `교원 초빙` 등 비학생 공지 즉시 제외)
  2. **Gemini API (`google-genai`)**로 학생 유용성 판별 + 핵심 요약 + 대상/마감일 추출
- **무료 티어 안전장치**:
  - 1회 실행당 최대 AI 호출 수 제한 (`MAX_AI_CALLS_PER_RUN=10`)
  - 호출 간 대기 시간(`AI_REQUEST_DELAY_SEC=4.0`) 및 `429` 발생 시 안전 중단 (다음 실행에서 이어서 처리)
- **원문 링크 + 첨부파일 표시**: Discord Embed 제목 클릭 시 원문 이동 + 본문 내 바로가기 링크 및 첨부파일 목록 제공
- **중복 방지**: `data/sent_notices.json`에 처리된 글 번호(`ntt_sn`) 저장

---

## 1. 사전 준비 (무료)

1. **Discord Webhook URL 발급**
   - 공지를 받을 디스코드 채널 설정(⚙️) → `연동` → `웹후크` → `새 웹후크` → `웹후크 URL 복사`
2. **Gemini API 키 발급 (무료 티어)**
   - [Google AI Studio](https://aistudio.google.com/) 로그인 → `Get API key` → `Create API key`

---

## 2. 로컬 실행 방법

```bash
# 1. 가상환경 생성 및 패키지 설치
python -m venv .venv
# Windows PowerShell:
.venv\Scripts\Activate.ps1
pip install -r requirements.txt

# 2. 환경 변수 파일 생성
copy .env.example .env
# .env 파일을 열어 DISCORD_WEBHOOK_URL, GEMINI_API_KEY 입력
```

### 첫 실행 (기존 공지 스팸 방지)
처음 실행할 때 게시판의 옛날 공지까지 한꺼번에 알림이 가는 것을 막으려면 `--seed` 옵션으로 현재 목록만 저장하세요.

```bash
python -m src.main --seed
```

### 테스트 실행 (디스코드 전송 없이 요약 결과만 확인)

```bash
python -m src.main --dry-run --board scholarship --limit 2
```

### 실제 실행

```bash
python -m src.main
```

---

## 3. GitHub Actions로 24시간 무료 자동 실행

서버나 개인 PC를 켜두지 않고 GitHub Actions의 무료 크론잡으로 매시간 자동 실행할 수 있습니다.

1. 이 프로젝트를 본인 GitHub 리포지토리에 업로드합니다. (Private 리포지토리도 가능)
2. GitHub 리포지토리 → `Settings` → `Secrets and variables` → `Actions` → `New repository secret`에서 아래 2개를 추가합니다:
   - `DISCORD_WEBHOOK_URL`
   - `GEMINI_API_KEY`
3. `Actions` 탭 → `CWNU Notice Discord Webhook` → `Run workflow` 클릭 시:
   - 첫 실행에는 `seed_only`를 `true`로 두고 실행해 기존 공지를 시드하는 것을 권장합니다.
   - 이후 매시 정각(`0 * * * *`)마다 자동으로 새 공지를 확인하고 `data/sent_notices.json`을 업데이트합니다.
