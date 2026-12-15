# 창원대학교 & 컴퓨터공학과 공지 AI 요약 디스코드 웹후크 봇 (`CWNU_Alarm`)

국립창원대학교 전체 공개 게시판(6개)과 **컴퓨터공학과 전용 게시판(5개)**을 주기적으로 확인해 **창원대 재학생에게 유용하거나 컴퓨터공학과에 필요한 공지**만 Gemini AI로 선별·요약하고, 원문 링크와 함께 디스코드 웹후크로 전송합니다.

## 수집 대상 게시판 (총 11개)

* **컴퓨터공학과 (`/ce/`)**: `컴공 학사공지`, `컴공 학과공지`, `컴공 장학공지`, `컴공 대외활동`, `컴공 취업정보`
* **창원대학교 전체 (`/kor/`, `/portal/`)**: `공지사항`, `학사안내`, `장학안내`, `등록안내`, `채용모집`, `행사`

## 주요 기능

* **학생 + 컴공과 맞춤 AI 필터링**:
  * 장학·학사·등록·졸업·기숙사 등 **전교생 필수/유용 공지** 선별
  * SW중심대학, 캡스톤디자인, 봉림소프트웨어대전, 해커톤, IT/개발자 채용·인턴, AI/코딩 특강 등 **컴퓨터공학과 맞춤 공지**는 `💻 [컴공 추천]` 배지로 강조
* **무료 티어 안전장치**:
  * 1차 키워드 필터링으로 입찰/수의계약/교직원 채용 등 비학생 공지 즉시 제외
  * 게시판 간 라운드 로빈 선택 + `MAX_AI_CALLS_PER_RUN=10` + 호출 간 4초 대기(`AI_REQUEST_DELAY_SEC=4.0`)
  * `429` 할당량 초과 시 중단하고 다음 실행에서 누락 없이 이어서 처리
* **포스터 공지 대응**: 본문 텍스트가 없는 이미지 포스터 공지도 제목/첨부파일로 판단하며, Embed 하단에 포스터 이미지를 함께 표시

---

## 실행 및 자동화 가이드

### 1단계: API 키 & 웹후크 URL 준비 (모두 무료)
1. **Discord Webhook URL**: 공지 받을 디스코드 채널 설정(⚙️) → `연동` → `웹후크` → `새 웹후크` → `웹후크 URL 복사`
2. **Gemini API 키**: [Google AI Studio](https://aistudio.google.com/) → `Get API key` → `Create API key`

### 2단계: 로컬에서 테스트 실행하기 (Windows PowerShell)

```powershell
# 1. 가상환경 활성화 (처음이라면 생성 후 설치)
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt

# 2. .env 파일 생성 및 값 입력
copy .env.example .env
# .env 파일을 열어 DISCORD_WEBHOOK_URL, GEMINI_API_KEY 입력

# 3. [중요] 첫 실행 시 기존 옛날 공지 스팸 방지용 시드(초기 ID 저장)
python -m src.main --seed

# 4. 특정 게시판만 디스코드를 보내지 않고 콘솔에서 테스트해보기
python -m src.main --dry-run --board ce_career --limit 2

# 5. 실제 실행 (디스코드 전송)
python -m src.main
```

### 3단계: GitHub Actions로 24시간 무료 자동 실행하기
내 PC를 켜두지 않아도 GitHub Actions가 매시 정각(`0 * * * *`)마다 자동으로 실행됩니다.

1. GitHub 리포지토리(`https://github.com/nubuzella/CWNU_Alarm`) → **Settings** → **Secrets and variables** → **Actions** → **New repository secret**
2. 아래 2개의 Secret 등록:
   * `DISCORD_WEBHOOK_URL`: 복사한 디스코드 웹후크 URL
   * `GEMINI_API_KEY`: Google AI Studio API 키
3. **Actions** 탭 → **CWNU Notice Discord Webhook** → **Run workflow**:
   * **처음 한 번만** `seed_only`를 `true`로 설정하고 실행하면 현재 올라온 기존 공지들을 알림 없이 기록합니다.
   * 이후에는 매시 정각마다 새로 올라온 공지만 자동으로 요약해서 디스코드로 전송합니다.
