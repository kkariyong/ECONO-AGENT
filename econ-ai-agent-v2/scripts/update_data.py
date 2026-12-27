#!/usr/bin/env python3
"""
경제교육 AI 에이전트 v2 — 매일 오전 6시(KST) 자동 갱신 스크립트
- Python 표준 라이브러리만 사용 (별도 pip 설치 불필요)
- 7개국 주요 매체 RSS 수집 (미국 10 · 일본 7 · 태국 5 · 중국 5 · 요르단 3 · 프랑스 3 · 한국 10 = 43건)
- 해외 기사 제목·요약 자동 한국어 번역 (Google Translate 무료 엔드포인트 -> 실패 시 MyMemory 폴백)
- 환율 매일 갱신 (open.er-api.com -> 실패 시 api.frankfurter.app 폴백) + 10년 환율 추이 자동 업데이트
- 어떤 RSS가 실패하더라도 직전 data/latest.json 정상 데이터를 유지해 화면이 비지 않음
"""

from __future__ import annotations

import datetime as dt
import html
import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT_PATH = os.path.join(ROOT_DIR, "data", "latest.json")
HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; EconEduAgentBot/2.0)"}

ECON_RSS_SOURCES = [
    {"region": "kr", "flag": "🇰🇷", "regionLabel": "한국", "sourceName": "연합뉴스 경제", "url": "https://www.yna.co.kr/rss/economy.xml", "lang": "ko"},
    {"region": "us", "flag": "🇺🇸", "regionLabel": "미국", "sourceName": "CNBC Economy (美 현지)", "url": "https://www.cnbc.com/id/20910258/device/rss/rss.html", "lang": "en"},
    {"region": "jp", "flag": "🇯🇵", "regionLabel": "일본", "sourceName": "The Japan Times (日 현지)", "url": "https://www.japantimes.co.jp/feed/business/", "lang": "en"},
    {"region": "cn", "flag": "🇨🇳", "regionLabel": "중국", "sourceName": "China Daily Business (中 현지)", "url": "https://www.chinadaily.com.cn/rss/bizchina_rss.xml", "lang": "en"},
    {"region": "th", "flag": "🇹🇭", "regionLabel": "태국", "sourceName": "Bangkok Post Business (泰 현지)", "url": "https://www.bangkokpost.com/rss/data/business.xml", "lang": "en"},
]

# 정확히 요청하신 7개국·43건 구성 (미국 10, 일본 7, 태국 5, 중국 5, 요르단 3, 프랑스 3, 한국 10)
SOCIAL_RSS_GROUPS = {
    "us": [
        {"flag": "🇺🇸", "regionLabel": "미국", "category": "미국 · 종합", "sourceName": "CNN (美 현지)", "url": "http://rss.cnn.com/rss/edition_world.rss", "limit": 4},
        {"flag": "🇺🇸", "regionLabel": "미국", "category": "미국 · 주요", "sourceName": "NYT (美 현지)", "url": "https://rss.nytimes.com/services/xml/rss/nyt/World.xml", "limit": 3},
        {"flag": "🇺🇸", "regionLabel": "미국", "category": "미국 · 주요", "sourceName": "Washington Post (美 현지)", "url": "https://feeds.washingtonpost.com/rss/world", "limit": 2},
        {"flag": "🇺🇸", "regionLabel": "미국", "category": "미국 · 경제", "sourceName": "WSJ (美 현지)", "url": "https://feeds.content.dowjones.io/public/rss/RSSWorldNews", "limit": 1},
    ],
    "jp": [
        {"flag": "🇯🇵", "regionLabel": "일본", "category": "일본 · 종합", "sourceName": "아사히신문 (日 현지)", "url": "https://www.asahi.com/rss/asahi/newsheadlines.rdf", "limit": 2},
        {"flag": "🇯🇵", "regionLabel": "일본", "category": "일본 · 주요", "sourceName": "요미우리/NHK (日 현지)", "url": "https://www3.nhk.or.jp/rss/news/cat0.xml", "limit": 2},
        {"flag": "🇯🇵", "regionLabel": "일본", "category": "일본 · 종합", "sourceName": "Yahoo Japan / Japan Times (日 현지)", "url": "https://www.japantimes.co.jp/feed/national/", "limit": 3},
    ],
    "th": [
        {"flag": "🇹🇭", "regionLabel": "태국", "category": "태국 · 주요", "sourceName": "Bangkok Post (泰 현지)", "url": "https://www.bangkokpost.com/rss/data/topstories.xml", "limit": 3},
        {"flag": "🇹🇭", "regionLabel": "태국", "category": "태국 · 사회", "sourceName": "Nation Thailand (泰 현지)", "url": "https://www.nationthailand.com/rss/news", "limit": 2},
    ],
    "cn": [
        {"flag": "🇨🇳", "regionLabel": "중국", "category": "중국 · 종합", "sourceName": "Global Times (中 현지)", "url": "https://www.globaltimes.cn/rss/outbrain.xml", "limit": 3},
        {"flag": "🇨🇳", "regionLabel": "중국", "category": "중국 · 사회", "sourceName": "China Daily (中 현지)", "url": "https://www.chinadaily.com.cn/rss/china_rss.xml", "limit": 2},
    ],
    "jo": [
        {"flag": "🇯🇴", "regionLabel": "요르단", "category": "중동 · 주요", "sourceName": "Jordan Times", "url": "https://jordantimes.com/rss.xml", "limit": 3},
    ],
    "fr": [
        {"flag": "🇫🇷", "regionLabel": "프랑스", "category": "프랑스 · 종합", "sourceName": "Le Monde (佛 현지)", "url": "https://www.lemonde.fr/rss/une.xml", "limit": 3, "fallback_url": "https://www.rfi.fr/en/france/rss", "fallback_name": "RFI (佛 현지)"},
    ],
    "kr": [
        {"flag": "🇰🇷", "regionLabel": "한국", "category": "사회 · 국내", "sourceName": "연합뉴스", "url": "https://www.yna.co.kr/rss/society.xml", "limit": 4},
        {"flag": "🇰🇷", "regionLabel": "한국", "category": "종합 · 뉴스", "sourceName": "YTN", "url": "https://www.ytn.co.kr/_ln/0101_00.xml", "limit": 2},
        {"flag": "🇰🇷", "regionLabel": "한국", "category": "종합 · 사회", "sourceName": "한겨레", "url": "https://www.hani.co.kr/rss/", "limit": 2},
        {"flag": "🇰🇷", "regionLabel": "한국", "category": "종합 · 사회", "sourceName": "JTBC·KBS·조선", "url": "https://www.chosun.com/arc/outboundfeeds/rss/?outputType=xml", "limit": 2},
    ],
}

TARGET_COUNTS = {"us": 10, "jp": 7, "th": 5, "cn": 5, "jo": 3, "fr": 3, "kr": 10}


def http_get(url: str, timeout: int = 12) -> bytes:
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def clean_text(raw: str) -> str:
    txt = html.unescape(raw or "")
    txt = re.sub(r"<[^>]+>", " ", txt)
    txt = re.sub(r"\s+", " ", txt).strip()
    return txt


def looks_korean(text: str) -> bool:
    if not text:
        return True
    hangul = len(re.findall(r"[가-힣]", text))
    alpha = len(re.findall(r"[A-Za-z]", text))
    return hangul >= 4 and hangul >= alpha * 0.4


def translate_to_ko(text: str) -> tuple[str, bool]:
    """해외 기사 제목·요약을 무료 엔드포인트로 한국어 번역 (실패 시 원문 유지)."""
    text = clean_text(text)
    if not text or looks_korean(text):
        return text, False

    short = text[:450]
    # 1차: Google Translate 비공식 무료 엔드포인트 (API 키 불필요)
    try:
        q = urllib.parse.urlencode({"client": "gtx", "sl": "auto", "tl": "ko", "dt": "t", "q": short})
        url = f"https://translate.googleapis.com/translate_a/single?{q}"
        payload = json.loads(http_get(url, timeout=8).decode("utf-8"))
        translated = "".join(seg[0] for seg in payload[0] if seg and seg[0]).strip()
        if translated and translated != short:
            return translated, True
    except Exception:
        pass

    # 2차: MyMemory 무료 폴백
    try:
        q = urllib.parse.urlencode({"q": short[:350], "langpair": "en|ko"})
        url = f"https://api.mymemory.translated.net/get?{q}"
        payload = json.loads(http_get(url, timeout=8).decode("utf-8"))
        translated = clean_text(payload.get("responseData", {}).get("translatedText", ""))
        if translated and "MYMEMORY WARNING" not in translated.upper() and translated != short:
            return translated, True
    except Exception:
        pass

    return text, False


def parse_rss_items(xml_bytes: bytes, max_items: int = 5) -> list[dict]:
    root = ET.fromstring(xml_bytes)
    items = []
    # RSS 2.0 (<item>) & RDF/Atom 호환
    for elem in root.iter():
        tag = elem.tag.split("}")[-1].lower()
        if tag in ("item", "entry"):
            title = ""
            desc = ""
            link = ""
            pub = ""
            for child in elem:
                ct = child.tag.split("}")[-1].lower()
                if ct == "title" and not title:
                    title = clean_text(child.text or "")
                elif ct in ("description", "summary") and not desc:
                    desc = clean_text(child.text or "")
                elif ct == "link" and not link:
                    link = (child.text or "").strip() or child.attrib.get("href", "").strip()
                elif ct in ("pubdate", "updated", "published", "date") and not pub:
                    pub = (child.text or "").strip()
            if title and link:
                items.append({
                    "title": title,
                    "summary": desc[:260] if desc else title,
                    "link": link,
                    "date": pub[:16] if pub else "",
                })
            if len(items) >= max_items:
                break
    return items


def fetch_fx_rates(prev_fx: dict) -> tuple[dict, str]:
    """USD 기준 KRW/JPY/CNY/THB 환율을 조회해 1일 변동폭과 함께 반환."""
    rates = None
    source_label = ""

    # 1차: open.er-api.com (무료, 키 불필요)
    try:
        raw = json.loads(http_get("https://open.er-api.com/v6/latest/USD", timeout=10).decode("utf-8"))
        r = raw.get("rates", {})
        if all(k in r for k in ("KRW", "JPY", "CNY", "THB")):
            rates = r
            source_label = "open.er-api.com"
    except Exception as exc:
        print(f"[FX WARN] open.er-api.com 실패: {exc}")

    # 2차: Frankfurter 무료 폴백
    if not rates:
        try:
            raw = json.loads(http_get("https://api.frankfurter.app/latest?from=USD&to=KRW,JPY,CNY,THB", timeout=10).decode("utf-8"))
            r = raw.get("rates", {})
            if all(k in r for k in ("KRW", "JPY", "CNY", "THB")):
                rates = r
                source_label = "frankfurter.app"
        except Exception as exc:
            print(f"[FX WARN] frankfurter.app 실패: {exc}")

    if not rates:
        print("[FX KEEP] 모든 환율 API 실패 — 직전 환율 유지")
        return prev_fx, "cached"

    krw_per_usd = float(rates["KRW"])
    computed = {
        "USD": ("미국 달러", "🇺🇸", 1, krw_per_usd),
        "JPY": ("일본 엔", "🇯🇵", 100, krw_per_usd / float(rates["JPY"])),
        "CNY": ("중국 위안", "🇨🇳", 1, krw_per_usd / float(rates["CNY"])),
        "THB": ("태국 바트", "🇹🇭", 1, krw_per_usd / float(rates["THB"])),
    }

    out = {}
    for code, (name, flag, unit, per_unit) in computed.items():
        prev_val = float(prev_fx.get(code, {}).get("krwPerUnit", per_unit))
        delta_disp = round((per_unit - prev_val) * unit, 2)
        delta_pct = round(((per_unit - prev_val) / prev_val * 100) if prev_val else 0.0, 2)
        out[code] = {
            "code": code,
            "name": name,
            "flag": flag,
            "unit": unit,
            "krwPerUnit": round(per_unit, 4),
            "delta": delta_disp,
            "deltaPct": delta_pct,
        }
    return out, source_label


def update_fx_history(history: dict, fx_rates: dict, kst_now: dt.datetime) -> dict:
    """10년 환율 추이의 현재 연월(YYYY-MM) 값을 최신 환율로 갱신/추가."""
    if not isinstance(history, dict):
        return history
    ym = kst_now.strftime("%Y-%m")
    for code, mult in (("USD", 1), ("JPY", 100), ("CNY", 1), ("THB", 1)):
        if code not in history or code not in fx_rates:
            continue
        pts = history[code].get("points", [])
        if not pts:
            continue
        val = round(float(fx_rates[code]["krwPerUnit"]) * mult, 2)
        base_val = float(pts[0][1])
        pct = round((val - base_val) / base_val * 100, 2) if base_val else 0.0
        if pts[-1][0] == ym:
            pts[-1] = [ym, val, pct]
        else:
            pts.append([ym, val, pct])
    return history


def main() -> None:
    kst = dt.timezone(dt.timedelta(hours=9))
    now_kst = dt.datetime.now(kst)
    today_str = now_kst.strftime("%Y-%m-%d")
    stamp = now_kst.strftime("%Y-%m-%d %H:%M KST")

    with open(OUT_PATH, "r", encoding="utf-8") as f:
        data = json.load(f)

    # 1. 환율 갱신 + 10년 차트 최신 점 반영
    new_fx, fx_src = fetch_fx_rates(data.get("fxRates", {}))
    data["fxRates"] = new_fx
    data["fxSource"] = fx_src
    data["fxUpdatedAt"] = stamp
    data["fxHistory10Y"] = update_fx_history(data.get("fxHistory10Y", {}), new_fx, now_kst)
    print(f"[FX] ({fx_src}) USD={new_fx['USD']['krwPerUnit']:.2f}, 100JPY={new_fx['JPY']['krwPerUnit']*100:.2f}, CNY={new_fx['CNY']['krwPerUnit']:.2f}, THB={new_fx['THB']['krwPerUnit']:.2f}")

    # 2. 7개국 주요 이슈 RSS 수집 + 해외 기사 자동 한국어 번역
    prev_by_region: dict[str, list[dict]] = {}
    for item in data.get("socialIssues", []):
        r = item.get("region", "")
        if r in TARGET_COUNTS:
            prev_by_region.setdefault(r, []).append(item)

    merged_social: list[dict] = []
    translated_count = 0

    for region in ("kr", "us", "jp", "th", "cn", "jo", "fr"):
        target = TARGET_COUNTS[region]
        region_items: list[dict] = []

        for src in SOCIAL_RSS_GROUPS[region]:
            fetched = []
            used_name = src["sourceName"]
            for candidate_url, candidate_name in (
                (src["url"], src["sourceName"]),
                (src.get("fallback_url"), src.get("fallback_name")),
            ):
                if not candidate_url:
                    continue
                try:
                    raw_xml = http_get(candidate_url, timeout=12)
                    fetched = parse_rss_items(raw_xml, max_items=src["limit"])
                    if fetched:
                        used_name = candidate_name
                        break
                except Exception as exc:
                    print(f"[RSS WARN] {region}/{candidate_name}: {exc}")

            for it in fetched[: src["limit"]]:
                title_orig = it["title"]
                if region == "kr":
                    title_ko, summary_ko = title_orig, it["summary"]
                else:
                    title_ko, did_t1 = translate_to_ko(title_orig)
                    summary_ko, did_t2 = translate_to_ko(it["summary"])
                    if did_t1 or did_t2:
                        translated_count += 1
                    time.sleep(0.15)  # 무료 번역 엔드포인트 보호
                region_items.append({
                    "region": region,
                    "flag": src["flag"],
                    "regionLabel": src["regionLabel"],
                    "category": src["category"],
                    "date": today_str,
                    "title": title_ko,
                    "titleOriginal": title_orig if region != "kr" else "",
                    "summary": summary_ko,
                    "sourceName": used_name,
                    "sourceUrl": it["link"],
                })

        # 부족분은 직전 정상 스냅샷에서 채워 정확히 목표 건수 유지
        if len(region_items) < target:
            need = target - len(region_items)
            existing_titles = {x["title"] for x in region_items}
            for prev_item in prev_by_region.get(region, []):
                if prev_item["title"] not in existing_titles:
                    region_items.append(prev_item)
                    if len(region_items) >= target:
                        break
            print(f"[FILL] {region}: 새 RSS 부족분 {need}건을 기존 스냅샷으로 보충 (최종 {len(region_items)}건)")
        else:
            region_items = region_items[:target]
            print(f"[OK] {region}: {len(region_items)}건 수집 완료")

        merged_social.extend(region_items)

    data["socialIssues"] = merged_social
    data["updatedAt"] = stamp

    with open(OUT_PATH, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

    print(f"[DONE] {stamp} | socialIssues={len(merged_social)} | translated={translated_count}")


if __name__ == "__main__":
    main()
