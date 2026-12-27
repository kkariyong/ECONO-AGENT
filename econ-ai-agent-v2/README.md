# 경제교육 AI 에이전트 v2 (`kkariyong / ECONO-AGENT`)

매일 **한국시간 오전 06:00**에 **7개국 주요 매체 이슈 43건 자동 수집·한국어 번역** + **환율 및 10년 환율 추이 자동 갱신**이 되도록 수정한 v2 패키지입니다.

## 주요 개선 사항 (v2)
- **정확한 7개국 · 43건 구성:** 미국 10(CNN·NYT·WaPo·WSJ), 일본 7(아사히·요미우리·Yahoo Japan/Japan Times), 태국 5(Bangkok Post·Nation Thailand), 중국 5(Global Times·China Daily), 요르단 3(Jordan Times), 프랑스 3(Le Monde 우선·실패 시 RFI 폴백), 한국 10(연합뉴스·YTN·한겨레·JTBC/KBS/조선).
- **자동 한국어 번역:** `scripts/update_data.py`가 해외 기사 제목·요약을 무료 번역 엔드포인트로 자동 한국어 번역해 `data/latest.json`에 저장합니다(번역 실패 시 원문 유지).
- **환율 매일 갱신 + 10년 차트 자동 반영:** `open.er-api.com` → 실패 시 `frankfurter.app` 폴백으로 KRW 기준 USD·100 JPY·CNY·THB 환율과 1일 변동폭, 10년 추이 차트의 최신 연월 데이터를 함께 갱신합니다.
- **캐시 우회(`?v=타임스탬프`) & 헤더 시각 표시:** 브라우저가 어제 화면을 캐시로 보여주지 않도록 수정했고, 상단에 **마지막 업데이트 시각(KST)**을 바로 표시합니다.

## 기존 `ECONO-AGENT` 저장소에 덮어쓰기 (2분 완료)
1. GitHub `kkariyong/ECONO-AGENT` 접속 → **Add file → Upload files** 클릭.
2. 압축 해제한 `index.html`, `data/latest.json`, `scripts/update_data.py`, `README.md`를 드래그해 올리고 **Commit changes**.
   - `.github/workflows/daily-update.yml`도 변경하려면 폴더 경로를 맞춰 올리거나 GitHub 웹에서 해당 파일을 열어 내용을 덮어쓰세요.
3. 저장소 **Settings → Actions → General → Workflow permissions**가 **Read and write permissions**인지 확인 후 **Save**.
4. 상단 **Actions** 탭 → **Daily Econ Data Update (06:00 KST)** → **Run workflow**를 한 번 실행해 녹색 체크를 확인합니다.
5. 1~2분 뒤 `https://kkariyong.github.io/ECONO-AGENT/`를 새로고침하면 상단 시각과 7개국 번역 이슈, 최신 환율이 바로 반영됩니다.
