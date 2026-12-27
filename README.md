# 경제교육 AI 에이전트 — 최종 완성본 (매일 오전 6시 자동 갱신)

별도 유료 서버 없이 **GitHub Pages + GitHub Actions**만으로 매일 **한국시간 오전 06:00**에 최신 글로벌 경제·사회 뉴스와 환율을 자동 갱신하고, 휴대폰·PC 브라우저에서 앱처럼 열어 볼 수 있는 최종 패키지입니다.

## 포함된 파일 (5개)

- `index.html`: 최종 경제학습지 웹앱
  - 5개국(한국·미국·일본·중국·태국) 최신 경제 뉴스 및 입문/초급/중급 해설
  - 실시간 환율 계산기 & **10년 환율 추이(2016~2026) 인터랙티브 차트** (전체 비교 % / 개별 통화)
  - **각국 핵심 인사이트** (경제 · 10년 환율 · 사회 종합 + 국가별 필터)
  - **7개국 주요 매체 사회이슈 43건** (한국 10·미국 10·일본 7·태국 5·중국 5·요르단 Jordan Times 3·독일 Der Spiegel 3)
  - 오늘의 시사 경제 용어 플래시카드 · 퀴즈 · AI 튜터 UI
  - iPhone/모바일 웹뷰 호환성 보강(`DOMContentLoaded` 지연 실행 방지, 안전한 날짜 파싱, 아이콘 예외 처리)
- `data/latest.json`: 최종 스냅샷 데이터 (오프라인에서도 즉시 표시되며, GitHub Actions가 매일 오전 6시에 덮어씀)
- `scripts/update_data.py`: 7개국 현지 언론사 RSS + 무료 환율 API(`open.er-api.com`) 자동 수집 스크립트 (Python 표준 라이브러리만 사용)
- `.github/workflows/daily-update.yml`: 매일 `0 21 * * *` (UTC 21:00 = **KST 오전 06:00**) 자동 실행 워크플로우
- `README.md`: 현재 안내 문서

## 1회 설정으로 매일 자동 확인하기 (GitHub Pages + Actions)

1. **저장소 만들기:** GitHub 로그인 → 우측 상단 **+** → **New repository** → 이름 입력(예: `econ-ai-agent`) → **Public** 선택 → **Create repository**.
2. **파일 5개 업로드:** **Add file → Upload files**로 압축 해제한 파일·폴더 전체를 올립니다.
   - **중요 (숨김 폴더 `.github`):** `.github` 폴더가 보이지 않으면
     - Windows 파일 탐색기: **보기 → 표시 → 숨긴 항목** 체크
     - Mac Finder: **`Cmd + Shift + .`**
   - 또는 **Add file → Create new file**에서 파일명에 `.github/workflows/daily-update.yml`을 직접 입력해 내용을 붙여 넣어도 됩니다.
3. **Actions 쓰기 권한 켜기:** 저장소 **Settings → Actions → General → Workflow permissions** → **Read and write permissions** 선택 → **Save**.
4. **GitHub Pages 켜기:** 저장소 **Settings → Pages** → Source를 **Deploy from a branch**, Branch를 **`main` / `/ (root)`**로 설정 → **Save**. 약 1~2분 뒤 상단에 접속 주소(`https://<아이디>.github.io/<저장소이름>/`)가 생성됩니다.
5. **즉시 테스트:** 상단 **Actions** 탭 → **Daily Econ Data Update (06:00 KST)** → **Run workflow** 클릭. 완료 후 매일 오전 6시경(KST) `data/latest.json`이 자동 갱신됩니다.
6. **휴대폰 홈 화면에 추가:** 발급된 주소를 Safari(iPhone) 또는 Chrome(Android)으로 연 뒤 **공유 → 홈 화면에 추가**를 누르면 매일 아침 앱처럼 한 번에 열어 볼 수 있습니다.

## 인터넷 연결 없이 내 기기에서 바로 여는 방법

- **iPhone:** zip 저장 → **파일(Files)** 앱에서 탭해 압축 해제 → `index.html` 탭 (또는 공유 → Safari로 열기)
- **PC:** 압축 해제 후 `index.html` 더블클릭, 또는 로컬 서버 실행:
  ```bash
  python3 scripts/update_data.py
  python3 -m http.server 8000
  ```

## 문제 해결 참고

- 일부 해외 언론사는 서버 IP나 정책에 따라 RSS 접속을 일시 제한할 수 있습니다. 이때 스크립트는 오류를 출력하되 **직전 정상 데이터를 그대로 유지**해 화면이 비지 않도록 보호합니다.
- Gemini 채팅 내 **'매일 글로벌 경제·사회 브리핑 업데이트'** 예약 작업도 그대로 켜 두시면 GitHub 설정 전에도 매일 새벽~이른 아침 채팅으로 요약을 받아보실 수 있습니다.
