# 경제교육 AI 에이전트 v3 (매일 오전 6시 KST 자동 갱신)

7개국 주요 매체 **43건** 주요 이슈(미국 10 · 일본 7 · 태국 5 · 중국 5 · 요르단 3 · 프랑스 3 · 한국 10), 해외 기사 **한국어 자동 번역**, **오늘의 경제 용어·퀴즈 매일 자동 순환**, **환율·10년 환율 추이 매일 갱신**을 포함한 최종 패키지입니다.

## v3에서 수정된 3가지 핵심 사항
1. **오래된 CNN 기사(2023년) 차단 + 최신 RSS 전환**
   - 갱신이 멈춘 구형 CNN RSS 대신 `Google News RSS (when:2d / when:3d)`를 사용합니다.
   - 실제 `pubDate`를 파싱해 7일 이상 오래된 기사와 날짜 없는 기사는 제외하고, 원 기사 날짜를 그대로 표시합니다.
   - 제목 끝의 ` - CNN`, ` - The New York Times` 등 매체명 꼬리표도 자동으로 정리합니다.
2. **해외 기사 한국어 자동 번역 안정화**
   - GitHub Actions에서 `deep-translator`를 설치하고, `deep-translator → Google Translate gtx → MyMemory` 3단계 폴백 체인으로 번역합니다.
   - 번역 결과에 한글이 실제로 포함됐는지 검증하고, 성공/실패 건수를 Actions 로그에 출력합니다.
3. **오늘의 경제 용어 & 퀴즈 매일 자동 업데이트**
   - 32개 시사 경제 용어·퀴즈 뱅크에서 오늘 뉴스 키워드와 KST 날짜를 기준으로 매일 3개씩 자동 순환(`dailyTerms`, `dailyQuiz`, `termsUpdatedAt`)됩니다.
   - 오프라인/`file://` 환경에서도 KST 날짜 기준으로 자동 회전됩니다.

## 구성 파일 (5개)
- `index.html`: 메인 웹앱 (캐시 무력화 `?v=Date.now()`, 업데이트 시각 배지, 용어 날짜 배지)
- `data/latest.json`: 최신 검증 스냅샷 (43건 한국어 번역 이슈 + 최신 환율 + 오늘의 경제 용어/퀴즈 3종)
- `scripts/update_data.py`: 매일 06:00 KST 실행되는 RSS·번역·환율·용어 갱신 스크립트
- `.github/workflows/daily-update.yml`: GitHub Actions 스케줄러 (`deep-translator` 자동 설치 포함)
- `README.md`: 안내 문서

## GitHub (`kkariyong/ECONO-AGENT`) 덮어쓰기 방법
1. 아래 **4개 파일**을 기존 저장소 같은 경로에 덮어쓰기 업로드합니다.
   - `index.html`
   - `data/latest.json`
   - `scripts/update_data.py`
   - `.github/workflows/daily-update.yml` (**필수!** `deep-translator` 설치 단계가 추가되었습니다)
2. GitHub 저장소 **Actions** 탭 → **Daily Econ Data Update (06:00 KST)** → **Run workflow**를 한 번 눌러 즉시 테스트합니다.
3. 이후 매일 오전 **06:00 KST** (`UTC 21:00`)에 자동 갱신되며, 스마트폰에서 `https://kkariyong.github.io/ECONO-AGENT/`를 새로고침하면 바로 반영됩니다.
