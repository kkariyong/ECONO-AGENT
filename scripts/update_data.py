#!/usr/bin/env python3
"""
경제교육 AI 에이전트 자동 갱신 스크립트
- 표준 라이브러리만 사용 (별도 pip 설치 불필요)
- 한국·미국·일본·중국·태국 현지 매체 RSS 수집
- 무료 환율 API (open.er-api.com)로 KRW 기준 USD / 100 JPY / CNY / THB 환율 갱신
- 결과를 data/latest.json 으로 저장 (실패한 항목은 기존 스냅샷 값 유지)
"""

from __future__ import annotations

import datetime as dt
import html
import json
import os
import re
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT_PATH = os.path.join(ROOT_DIR, "data", "latest.json")
HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; EconEduAgentBot/1.0)"}

# 각국 현지 매체 RSS 피드 (필요 시 원하는 언론사 RSS URL로 교체 가능)
RSS_SOURCES = [
    {
        "region": "kr",
        "flag": "🇰🇷",
        "regionLabel": "한국",
        "sourceName": "연합뉴스 경제 (韓)",
        "url": "https://www.yna.co.kr/rss/economy.xml",
    },
    {
        "region": "us",
        "flag": "🇺🇸",
        "regionLabel": "미국",
        "sourceName": "CNBC Economy (美 현지)",
        "url": "https://www.cnbc.com/id/20910258/device/rss/rss.html",
    },
    {
        "region": "jp",
        "flag": "🇯🇵",
        "regionLabel": "일본",
        "sourceName": "The Japan Times (日 현지)",
        "url": "https://www.japantimes.co.jp/feed/business/",
    },
    {
        "region": "cn",
        "flag": "🇨🇳",
        "regionLabel": "중국",
        "sourceName": "China Daily Business (中 현지)",
        "url": "https://www.chinadaily.com.cn/rss/bizchina_rss.xml",
    },
    {
        "region": "th",
        "flag": "🇹🇭",
        "regionLabel": "태국",
        "sourceName": "Bangkok Post Business (泰 현지)",
        "url": "https://www.bangkokpost.com/rss/data/business.xml",
    },
]

SOCIAL_RSS_SOURCES = [
    {"region": "kr", "flag": "🇰🇷", "regionLabel": "한국", "category": "사회 · 국내", "sourceName": "연합뉴스 (韓)", "url": "https://www.yna.co.kr/rss/society.xml", "limit": 5},
    {"region": "kr", "flag": "🇰🇷", "regionLabel": "한국", "category": "종합 · 정치", "sourceName": "YTN (韓)", "url": "https://www.ytn.co.kr/_ln/0101_00.xml", "limit": 3},
    {"region": "kr", "flag": "🇰🇷", "regionLabel": "한국", "category": "종합 · 사회", "sourceName": "한겨레 (韓)", "url": "https://www.hani.co.kr/rss/", "limit": 2},
    {"region": "us", "flag": "🇺🇸", "regionLabel": "미국", "category": "미국 · 종합", "sourceName": "CNN (美 현지)", "url": "http://rss.cnn.com/rss/edition_world.rss", "limit": 5},
    {"region": "us", "flag": "🇺🇸", "regionLabel": "미국", "category": "미국 · 경제", "sourceName": "NYT World (美 현지)", "url": "https://rss.nytimes.com/services/xml/rss/nyt/World.xml", "limit": 3},
    {"region": "us", "flag": "🇺🇸", "regionLabel": "미국", "category": "미국 · 주요", "sourceName": "CNBC Top (美 현지)", "url": "https://www.cnbc.com/id/15837362/device/rss/rss.html", "limit": 2},
    {"region": "jp", "flag": "🇯🇵", "regionLabel": "일본", "category": "일본 · 종합", "sourceName": "The Japan Times (日 현지)", "url": "https://www.japantimes.co.jp/feed/national/", "limit": 4},
    {"region": "jp", "flag": "🇯🇵", "regionLabel": "일본", "category": "일본 · 주요", "sourceName": "NHK World (日 현지)", "url": "https://www3.nhk.or.jp/rss/news/cat0.xml", "limit": 3},
    {"region": "th", "flag": "🇹🇭", "regionLabel": "태국", "category": "태국 · 주요", "sourceName": "Bangkok Post (泰 현지)", "url": "https://www.bangkokpost.com/rss/data/topstories.xml", "limit": 5},
    {"region": "cn", "flag": "🇨🇳", "regionLabel": "중국", "category": "중국 · 종합", "sourceName": "Global Times (中 현지)", "url": "https://www.globaltimes.cn/rss/outbrain.xml", "limit": 3},
    {"region": "cn", "flag": "🇨🇳", "regionLabel": "중국", "category": "중국 · 사회", "sourceName": "China Daily (中 현지)", "url": "https://www.chinadaily.com.cn/rss/china_rss.xml", "limit": 2},
    {"region": "jo", "flag": "🇯🇴", "regionLabel": "요르단", "category": "중동 · 주요", "sourceName": "Jordan Times", "url": "https://jordantimes.com/rss.xml", "limit": 3},
    {"region": "de", "flag": "🇩🇪", "regionLabel": "독일", "category": "독일 · 주요", "sourceName": "Der Spiegel (獨 현지)", "url": "https://www.spiegel.de/schlagzeilen/tops/index.rss", "limit": 3},
]

FX_API_URL = "https://open.er-api.com/v6/latest/KRW"


def fetch_url(url: str, timeout: int = 15) -> bytes:
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def clean_text(raw: str) -> str:
    if not raw:
        return ""
    text = html.unescape(raw)
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def parse_rss_items(xml_bytes: bytes, max_items: int = 3) -> list[dict]:
    root = ET.fromstring(xml_bytes)
    items = []
    # RSS 2.0 (<item>) 및 Atom (<entry>) 모두 지원
    nodes = root.findall(".//item")
    if not nodes:
        nodes = root.findall(".//{http://www.w3.org/2005/Atom}entry")

    for node in nodes[:max_items]:
        title = clean_text(
            node.findtext("title")
            or node.findtext("{http://www.w3.org/2005/Atom}title")
            or ""
        )
        link = (
            node.findtext("link")
            or (
                node.find("{http://www.w3.org/2005/Atom}link").attrib.get("href", "")
                if node.find("{http://www.w3.org/2005/Atom}link") is not None
                else ""
            )
            or ""
        ).strip()
        desc = clean_text(
            node.findtext("description")
            or node.findtext("{http://www.w3.org/2005/Atom}summary")
            or ""
        )
        pub_date = clean_text(
            node.findtext("pubDate")
            or node.findtext("{http://www.w3.org/2005/Atom}updated")
            or ""
        )
        if title:
            items.append(
                {
                    "title": title,
                    "link": link,
                    "description": desc[:260] + ("…" if len(desc) > 260 else ""),
                    "pubDate": pub_date,
                }
            )
    return items


def fetch_fx_rates(existing_fx: dict) -> dict:
    updated = dict(existing_fx)
    try:
        payload = json.loads(fetch_url(FX_API_URL).decode("utf-8"))
        rates = payload.get("rates", {})
        # open.er-api.com/v6/latest/KRW 는 "1 KRW당 외화"를 반환하므로 역수로 환산
        specs = [
            ("USD", 1, 2, "1 USD"),
            ("JPY", 100, 0, "100 JPY"),
            ("CNY", 1, 2, "1 CNY"),
            ("THB", 1, 2, "1 THB"),
        ]
        for code, mult, decimals, label_prefix in specs:
            r = rates.get(code)
            if r and r > 0:
                krw_per_unit = 1.0 / float(r)
                display_val = krw_per_unit * mult
                updated[code] = {
                    "krwPerUnit": round(krw_per_unit, 4),
                    "label": f"{label_prefix} = {display_val:,.1f}원",
                    "decimals": decimals,
                }
        print("[OK] FX rates updated from open.er-api.com")
    except Exception as exc:
        print(f"[WARN] FX fetch failed, keeping previous values: {exc}")
    return updated


def load_existing() -> dict:
    if os.path.exists(OUT_PATH):
        try:
            with open(OUT_PATH, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception as exc:
            print(f"[WARN] Failed to read existing latest.json: {exc}")
    return {"fxRates": {}, "news": [], "socialIssues": []}


def kst_now_str() -> str:
    kst = dt.timezone(dt.timedelta(hours=9))
    return dt.datetime.now(kst).strftime("%Y-%m-%d %H:%M KST")


def kst_date_str() -> str:
    kst = dt.timezone(dt.timedelta(hours=9))
    return dt.datetime.now(kst).strftime("%Y-%m-%d")


def main() -> None:
    existing = load_existing()
    prev_news_by_region = {item["region"]: item for item in existing.get("news", [])}

    fx_rates = fetch_fx_rates(existing.get("fxRates", {}))

    new_news = []
    for src in RSS_SOURCES:
        reg = src["region"]
        try:
            raw = fetch_url(src["url"])
            parsed = parse_rss_items(raw, max_items=3)
            if not parsed:
                raise ValueError("RSS returned 0 items")
            lead = parsed[0]
            bullets = [p["title"] for p in parsed]
            if lead["description"]:
                bullets.append(lead["description"])
            new_news.append(
                {
                    "id": f"{reg}_auto",
                    "region": reg,
                    "flag": src["flag"],
                    "regionLabel": src["regionLabel"],
                    "date": kst_date_str(),
                    "title": lead["title"],
                    "sourceName": src["sourceName"],
                    "sourceUrl": lead["link"] or src["url"],
                    "bullets": bullets[:3],
                    "explain": {
                        "beginner": f"{src['regionLabel']} 현지 최신 경제 소식입니다. 위 핵심 헤드라인을 확인하고 궁금한 점은 AI 튜터 탭에서 물어보세요.",
                        "basic": f"{src['sourceName']} RSS에서 자동 수집한 최신 기사 3건입니다. 금리·환율·수출 지표와 연결해 흐름을 읽어보세요.",
                        "inter": f"원문 링크({src['sourceName']})에서 세부 지표와 시장 컨센서스를 확인하세요. 자동 수집 시각: {kst_now_str()}",
                    },
                    "tutorPrompt": f"{src['regionLabel']} 최신 경제 뉴스 흐름을 쉽게 설명해 주세요.",
                }
            )
            print(f"[OK] RSS fetched for {reg} ({src['sourceName']})")
        except Exception as exc:
            print(f"[WARN] RSS failed for {reg} ({src['url']}): {exc}")
            if reg in prev_news_by_region:
                new_news.append(prev_news_by_region[reg])

    new_social = []
    for src in SOCIAL_RSS_SOURCES:
        try:
            raw = fetch_url(src["url"])
            limit = int(src.get("limit", 3))
            parsed = parse_rss_items(raw, max_items=max(limit, 5))
            for item in parsed[:limit]:
                new_social.append(
                    {
                        "region": src["region"],
                        "flag": src["flag"],
                        "regionLabel": src["regionLabel"],
                        "category": src["category"],
                        "date": kst_date_str(),
                        "title": item["title"],
                        "summary": item["description"] or "원문 기사에서 상세 내용을 확인하세요.",
                        "sourceName": src["sourceName"],
                        "sourceUrl": item["link"] or src["url"],
                    }
                )
            print(f"[OK] Social RSS fetched ({src['sourceName']})")
        except Exception as exc:
            print(f"[WARN] Social RSS failed: {exc}")

    if not new_social:
        new_social = existing.get("socialIssues", [])

    output = {
        "updatedAt": kst_now_str(),
        "fxRates": fx_rates,
        "news": new_news,
        "socialIssues": new_social,
    }

    os.makedirs(os.path.dirname(OUT_PATH), exist_ok=True)
    with open(OUT_PATH, "w", encoding="utf-8") as f:
        json.dump(output, f, ensure_ascii=False, indent=2)
    print(f"[DONE] Saved {OUT_PATH} at {output['updatedAt']}")


if __name__ == "__main__":
    main()
