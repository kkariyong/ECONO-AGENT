#!/usr/bin/env python3
"""
경제교육 AI 에이전트 v3 — 매일 오전 6시(KST) 자동 갱신 스크립트
- Google News RSS(when:2d/3d) 기반 7개국 주요 매체 최신 기사 수집 (미국 10·일본 7·태국 5·중국 5·요르단 3·프랑스 3·한국 10 = 43건)
- Google News 제목 끝 매체명(" - CNN", " - The New York Times" 등) 자동 제거
- 실제 pubDate 파싱 기반 오래된 기사(7일 초과) 엄격 차단 + 원 기사 날짜 보존(오늘 날짜 덮어쓰기 금지)
- 3단계 한국어 자동 번역 체인 (deep-translator -> Google Translate gtx -> MyMemory) + 한글 포함 여부 검증 & 상세 로그
- 32개 시사 경제 용어·퀴즈 뱅크에서 오늘 뉴스 키워드 우선 + KST 날짜 기반 매일 3개 자동 회전(dailyTerms/dailyQuiz/termsUpdatedAt)
- 환율 매일 갱신 (open.er-api.com -> frankfurter.app) + 10년 환율 추이 최신 연월 반영
"""

from __future__ import annotations

import datetime as dt
import email.utils
import hashlib
import html
import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

try:
    from deep_translator import GoogleTranslator as DeepGoogleTranslator
except Exception:
    DeepGoogleTranslator = None

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT_PATH = os.path.join(ROOT_DIR, "data", "latest.json")
HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
    )
}
MAX_AGE_DAYS = 7
KST = dt.timezone(dt.timedelta(hours=9))


def gnews_url(query: str, hl: str, gl: str, ceid: str) -> str:
    q = urllib.parse.quote(query, safe="")
    return f"https://news.google.com/rss/search?q={q}&hl={hl}&gl={gl}&ceid={ceid}"


# 정확히 요청하신 7개국·43건 구성 (미국 10, 일본 7, 태국 5, 중국 5, 요르단 3, 프랑스 3, 한국 10)
SOCIAL_RSS_GROUPS = {
    "us": [
        {
            "flag": "🇺🇸",
            "regionLabel": "미국",
            "category": "미국 · 종합",
            "sourceName": "CNN (美 현지)",
            "lang": "en",
            "url": gnews_url("site:cnn.com when:2d", "en-US", "US", "US:en"),
            "limit": 3,
        },
        {
            "flag": "🇺🇸",
            "regionLabel": "미국",
            "category": "미국 · 주요",
            "sourceName": "NYT (美 현지)",
            "lang": "en",
            "url": gnews_url("site:nytimes.com when:2d", "en-US", "US", "US:en"),
            "fallback_url": "https://rss.nytimes.com/services/xml/rss/nyt/World.xml",
            "fallback_name": "NYT (美 현지)",
            "limit": 3,
        },
        {
            "flag": "🇺🇸",
            "regionLabel": "미국",
            "category": "미국 · 주요",
            "sourceName": "Washington Post (美 현지)",
            "lang": "en",
            "url": gnews_url("site:washingtonpost.com when:2d", "en-US", "US", "US:en"),
            "fallback_url": "https://feeds.washingtonpost.com/rss/world",
            "fallback_name": "Washington Post (美 현지)",
            "limit": 2,
        },
        {
            "flag": "🇺🇸",
            "regionLabel": "미국",
            "category": "미국 · 경제",
            "sourceName": "WSJ (美 현지)",
            "lang": "en",
            "url": gnews_url("site:wsj.com when:2d", "en-US", "US", "US:en"),
            "limit": 2,
        },
    ],
    "jp": [
        {
            "flag": "🇯🇵",
            "regionLabel": "일본",
            "category": "일본 · 종합",
            "sourceName": "아사히신문 (日 현지)",
            "lang": "ja",
            "url": gnews_url("site:asahi.com when:2d", "ja", "JP", "JP:ja"),
            "fallback_url": "https://www.asahi.com/rss/asahi/newsheadlines.rdf",
            "fallback_name": "아사히신문 (日 현지)",
            "limit": 2,
        },
        {
            "flag": "🇯🇵",
            "regionLabel": "일본",
            "category": "일본 · 종합",
            "sourceName": "Yahoo! JAPAN (日 현지)",
            "lang": "ja",
            "url": gnews_url("site:news.yahoo.co.jp when:2d", "ja", "JP", "JP:ja"),
            "limit": 3,
        },
        {
            "flag": "🇯🇵",
            "regionLabel": "일본",
            "category": "일본 · 주요",
            "sourceName": "요미우리신문 (日 현지)",
            "lang": "ja",
            "url": gnews_url("site:yomiuri.co.jp when:2d", "ja", "JP", "JP:ja"),
            "limit": 2,
        },
    ],
    "th": [
        {
            "flag": "🇹🇭",
            "regionLabel": "태국",
            "category": "태국 · 주요",
            "sourceName": "Bangkok Post (泰 현지)",
            "lang": "en",
            "url": gnews_url("site:bangkokpost.com when:3d", "en-US", "US", "US:en"),
            "fallback_url": "https://www.bangkokpost.com/rss/data/topstories.xml",
            "fallback_name": "Bangkok Post (泰 현지)",
            "limit": 3,
        },
        {
            "flag": "🇹🇭",
            "regionLabel": "태국",
            "category": "태국 · 사회",
            "sourceName": "Nation Thailand (泰 현지)",
            "lang": "en",
            "url": gnews_url("site:nationthailand.com when:3d", "en-US", "US", "US:en"),
            "fallback_url": gnews_url("site:thaipbsworld.com when:5d", "en-US", "US", "US:en"),
            "fallback_name": "Thai PBS World (泰 현지)",
            "limit": 2,
        },
    ],
    "cn": [
        {
            "flag": "🇨🇳",
            "regionLabel": "중국",
            "category": "중국 · 종합",
            "sourceName": "Global Times (中 현지)",
            "lang": "en",
            "url": gnews_url("site:globaltimes.cn when:3d", "en-US", "US", "US:en"),
            "fallback_url": "https://www.globaltimes.cn/rss/outbrain.xml",
            "fallback_name": "Global Times (中 현지)",
            "limit": 3,
        },
        {
            "flag": "🇨🇳",
            "regionLabel": "중국",
            "category": "중국 · 사회",
            "sourceName": "China Daily (中 현지)",
            "lang": "en",
            "url": gnews_url("site:chinadaily.com.cn when:3d", "en-US", "US", "US:en"),
            "fallback_url": "https://www.chinadaily.com.cn/rss/china_rss.xml",
            "fallback_name": "China Daily (中 현지)",
            "limit": 2,
        },
    ],
    "jo": [
        {
            "flag": "🇯🇴",
            "regionLabel": "요르단",
            "category": "중동 · 주요",
            "sourceName": "Jordan Times",
            "lang": "en",
            "url": gnews_url("site:jordantimes.com when:5d", "en-US", "US", "US:en"),
            "fallback_url": "https://jordantimes.com/rss.xml",
            "fallback_name": "Jordan Times",
            "limit": 3,
        },
    ],
    "fr": [
        {
            "flag": "🇫🇷",
            "regionLabel": "프랑스",
            "category": "프랑스 · 종합",
            "sourceName": "Le Monde (佛 현지)",
            "lang": "fr",
            "url": gnews_url("site:lemonde.fr when:3d", "fr", "FR", "FR:fr"),
            "fallback_url": "https://www.rfi.fr/en/france/rss",
            "fallback_name": "RFI (佛 현지)",
            "limit": 3,
        },
    ],
    "kr": [
        {
            "flag": "🇰🇷",
            "regionLabel": "한국",
            "category": "사회 · 국내",
            "sourceName": "연합뉴스",
            "lang": "ko",
            "url": gnews_url("site:yna.co.kr when:2d", "ko", "KR", "KR:ko"),
            "fallback_url": "https://www.yna.co.kr/rss/society.xml",
            "fallback_name": "연합뉴스",
            "limit": 2,
        },
        {
            "flag": "🇰🇷",
            "regionLabel": "한국",
            "category": "종합 · 뉴스",
            "sourceName": "YTN",
            "lang": "ko",
            "url": gnews_url("site:ytn.co.kr when:2d", "ko", "KR", "KR:ko"),
            "limit": 2,
        },
        {
            "flag": "🇰🇷",
            "regionLabel": "한국",
            "category": "종합 · 뉴스",
            "sourceName": "JTBC",
            "lang": "ko",
            "url": gnews_url("site:jtbc.co.kr when:2d", "ko", "KR", "KR:ko"),
            "limit": 2,
        },
        {
            "flag": "🇰🇷",
            "regionLabel": "한국",
            "category": "종합 · 사회",
            "sourceName": "KBS",
            "lang": "ko",
            "url": gnews_url("site:news.kbs.co.kr when:2d", "ko", "KR", "KR:ko"),
            "limit": 2,
        },
        {
            "flag": "🇰🇷",
            "regionLabel": "한국",
            "category": "종합 · 사회",
            "sourceName": "조선일보",
            "lang": "ko",
            "url": gnews_url("site:chosun.com when:2d", "ko", "KR", "KR:ko"),
            "limit": 1,
        },
        {
            "flag": "🇰🇷",
            "regionLabel": "한국",
            "category": "종합 · 사회",
            "sourceName": "한겨레",
            "lang": "ko",
            "url": gnews_url("site:hani.co.kr when:2d", "ko", "KR", "KR:ko"),
            "fallback_url": "https://www.hani.co.kr/rss/",
            "fallback_name": "한겨레",
            "limit": 1,
        },
    ],
}

TARGET_COUNTS = {"us": 10, "jp": 7, "th": 5, "cn": 5, "jo": 3, "fr": 3, "kr": 10}

# Google News 제목 뒤에 붙는 매체명 접미사 제거 패턴
TRAILING_OUTLET_RE = re.compile(
    r"\s+[-–—|]\s+("
    r"CNN(?:\s+Business|\s+World|\s+Politics|\s+International)?|"
    r"The New York Times|NYT(?:imes)?|New York Times|"
    r"The Washington Post|Washington Post|"
    r"The Wall Street Journal|WSJ|Wall Street Journal|"
    r"Yahoo!?\s*ニュース|Yahoo\s*Japan|朝日新聞(?:デジタル)?|読売新聞(?:オンライン)?|"
    r"Bangkok Post|Nation Thailand|Thai PBS World|"
    r"Global Times|China Daily|The Jordan Times|Jordan Times|"
    r"Le Monde(?:\.fr)?|RFI|France 24|"
    r"연합뉴스(?:TV)?|YTN|JTBC|KBS(?:\s*뉴스)?|조선일보|한겨레"
    r")\s*$",
    re.IGNORECASE,
)

# 32개 시사 경제 용어 + 매칭 퀴즈 뱅크 (매일 KST 날짜 & 뉴스 키워드 기반으로 3개씩 자동 순환)
TERMS_QUIZ_BANK = [
    {
        "keywords": ["근원", "core", "물가", "cpi", "pce", "inflation"],
        "term": {
            "id": "t_core",
            "category": "물가 · 거시",
            "title": "근원물가 (Core Inflation)",
            "sub": "일시적 변동을 뺀 진짜 물가 흐름",
            "meaning": "농산물·석유류처럼 날씨나 국제 정세에 크게 출렁이는 품목을 빼고 계산한 물가상승률입니다.",
            "example": "중앙은행은 일시적 유가 급등보다 근원물가 흐름을 보고 기준금리 방향을 결정합니다.",
        },
        "quiz": {
            "id": "q_core",
            "question": "근원물가(Core Inflation)를 계산할 때 제외하는 대표 품목은?",
            "options": ["주거비와 교육비", "농산물과 석유류(에너지)", "통신비와 의료비"],
            "answer": 1,
            "explain": "근원물가는 계절·국제유가 변동이 큰 농산물과 에너지를 제외해 물가의 기조적 흐름을 봅니다.",
        },
    },
    {
        "keywords": ["소비자심리", "ccsi", "소비", "심리", "consumer"],
        "term": {
            "id": "t_ccsi",
            "category": "심리지표 · 한국",
            "title": "소비자심리지수 (CCSI)",
            "sub": "100을 기준으로 보는 소비자들의 체감 경기",
            "meaning": "소비자들이 현재와 앞으로의 경기를 낙관하는지 비관하는지 수치화한 지표로, 100 이상이면 낙관입니다.",
            "example": "CCSI가 102.0이면 장기 평균보다는 소폭 낙관적이지만 하락세라면 소비 위축 신호로 읽습니다.",
        },
        "quiz": {
            "id": "q_ccsi",
            "question": "소비자심리지수(CCSI)가 100을 밑돌고 있다면 어떤 뜻인가요?",
            "options": ["소비가 장기 평균보다 과열 상태다", "소비자들의 체감 경기가 비관적이다", "환율이 하락하고 있다"],
            "answer": 1,
            "explain": "CCSI는 100이 장기 평균 기준선이며 100 미만이면 비관적 심리가 우세합니다.",
        },
    },
    {
        "keywords": ["기대인플레", "인플레", "물가", "예상"],
        "term": {
            "id": "t_exp_inf",
            "category": "물가 · 기대",
            "title": "기대인플레이션율",
            "sub": "앞으로 1년 뒤 물가가 얼마나 오를까?",
            "meaning": "가계·기업이 향후 1년간 예상하는 물가상승률로, 높아지면 임금·가격 인상 요구를 자극합니다.",
            "example": "기대인플레이션율이 2.7%로 오르면 중앙은행은 금리 인하를 더 신중하게 검토합니다.",
        },
        "quiz": {
            "id": "q_exp_inf",
            "question": "기대인플레이션율이 높아지면 생기기 쉬운 현상은?",
            "options": ["임금·가격 인상 요구가 커져 실제 물가를 자극", "시중 금리가 자동으로 0%가 됨", "수입품 가격이 무조건 하락"],
            "answer": 0,
            "explain": "물가가 오를 것이라 예상하면 근로자는 임금 인상을, 기업은 가격 인상을 앞당깁니다.",
        },
    },
    {
        "keywords": ["fomc", "연준", "fed", "금리", "powell"],
        "term": {
            "id": "t_fomc",
            "category": "통화정책 · 미국",
            "title": "FOMC (연방공개시장위원회)",
            "sub": "미국 기준금리를 결정하는 회의",
            "meaning": "미국 중앙은행(연준)이 연 8회 모여 기준금리와 자산 매입·축소 규모를 결정하는 핵심 기구입니다.",
            "example": "전 세계 주식·환율·채권 시장은 FOMC 성명서 문구 하나하나에 민감하게 반응합니다.",
        },
        "quiz": {
            "id": "q_fomc",
            "question": "미국 FOMC는 1년에 몇 번 정기 회의를 여나요?",
            "options": ["4회", "8회", "12회"],
            "answer": 1,
            "explain": "연준 FOMC는 약 6주 간격으로 연 8회 정기 회의를 개최합니다.",
        },
    },
    {
        "keywords": ["엔화", "boj", "일본", "캐리", "carry", "yen"],
        "term": {
            "id": "t_carry",
            "category": "통화정책 · 일본",
            "title": "엔 캐리 트레이드",
            "sub": "싼 이자로 엔화를 빌려 해외에 투자하는 전략",
            "meaning": "금리가 낮은 일본에서 엔화를 빌려 금리가 높은 미국·신흥국 자산에 투자하는 거래 기법입니다.",
            "example": "일본은행이 금리를 올리면 빌린 엔화를 갚으려는 자금이 이동해 글로벌 증시가 출렁일 수 있습니다.",
        },
        "quiz": {
            "id": "q_carry",
            "question": "일본은행이 기준금리를 올릴 때 '엔 캐리 트레이드 청산'이 일어나는 이유는?",
            "options": ["엔화 조달 비용이 올라 수익성이 낮아지기 때문", "미국 금리가 마이너스가 되기 때문", "일본 주식 거래가 중단되기 때문"],
            "answer": 0,
            "explain": "엔화 금리가 오르면 싼 이자로 빌려 투자하던 매력이 줄어 해외 자산을 팔고 엔화를 갚게 됩니다.",
        },
    },
    {
        "keywords": ["lpr", "중국", "인민은행", "위안", "pboc"],
        "term": {
            "id": "t_lpr",
            "category": "통화정책 · 중국",
            "title": "대출우대금리 (LPR)",
            "sub": "중국의 사실상 기준금리",
            "meaning": "중국 주요 은행이 우량 고객에게 적용하는 금리를 집계한 것으로, 1년물은 일반대출·5년물은 주택담보대출 기준입니다.",
            "example": "중국이 LPR을 동결하면 내수 부양보다 환율·자본유출 방어를 중시했다는 신호로 해석됩니다.",
        },
        "quiz": {
            "id": "q_lpr",
            "question": "중국에서 주택담보대출 금리의 기준으로 주로 쓰이는 LPR 만기는?",
            "options": ["3개월물", "1년물", "5년물"],
            "answer": 2,
            "explain": "1년물은 기업·일반 가계대출, 5년물은 주택담보대출의 핵심 기준금리 역할을 합니다.",
        },
    },
    {
        "keywords": ["환율", "달러", "원/달러", "강달러", "약달러", "fx"],
        "term": {
            "id": "t_fx",
            "category": "외환 · 기초",
            "title": "원/달러 환율 상승 (원화 약세)",
            "sub": "1달러를 사기 위해 더 많은 원화가 필요",
            "meaning": "원/달러 환율이 오르면 수출 기업은 유리하지만, 수입 물가와 해외여행 비용은 부담이 커집니다.",
            "example": "환율이 1,300원에서 1,400원으로 오르면 같은 달러 가격의 수입 원유도 원화로 더 비싸집니다.",
        },
        "quiz": {
            "id": "q_fx",
            "question": "원/달러 환율이 급등(원화 약세)할 때 일반적으로 유리한 쪽은?",
            "options": ["해외여행을 떠나는 관광객", "원자재를 수입하는 내수 기업", "달러로 결제받는 수출 기업"],
            "answer": 2,
            "explain": "같은 1달러를 벌어도 환전하면 원화 매출이 늘어나기 때문에 수출 기업에 유리합니다.",
        },
    },
    {
        "keywords": ["gdp", "성장률", "경기", "growth"],
        "term": {
            "id": "t_gdp",
            "category": "거시 · 성장",
            "title": "실질 GDP 성장률",
            "sub": "물가 상승 착시를 뺀 진짜 경제 성장",
            "meaning": "한 나라 안에서 새로 생산된 재화·서비스 가치에서 물가 변동을 제외하고 계산한 성장률입니다.",
            "example": "명목 GDP가 5% 늘었어도 물가가 3% 올랐다면 실질 성장률은 약 2% 수준입니다.",
        },
        "quiz": {
            "id": "q_gdp",
            "question": "경제의 진짜 생산량 증가를 비교할 때 명목 GDP 대신 쓰는 지표는?",
            "options": ["실질 GDP", "환율", "경상수지"],
            "answer": 0,
            "explain": "실질 GDP는 물가 상승 효과를 제거해 순수한 생산 증가폭을 보여줍니다.",
        },
    },
    {
        "keywords": ["pce", "소비지출", "연준"],
        "term": {
            "id": "t_pce",
            "category": "물가 · 미국",
            "title": "PCE 물가지수",
            "sub": "연준이 가장 중시하는 소비 물가 지표",
            "meaning": "개인소비지출(PCE)을 기준으로 측정한 물가지수로, 가격이 오른 품목 대신 대체품을 사는 소비 변화까지 반영합니다.",
            "example": "미 연준은 CPI보다 폭넓은 소비 바구니를 반영하는 근원 PCE 2%를 장기 목표로 삼습니다.",
        },
        "quiz": {
            "id": "q_pce",
            "question": "미 연준(Fed)이 물가 목표 2%의 공식 기준으로 삼는 지표는?",
            "options": ["빅맥지수", "PCE 물가지수", "코스피지수"],
            "answer": 1,
            "explain": "연준은 대체소비 효과까지 반영하는 개인소비지출(PCE) 물가지수를 공식 기준으로 삼습니다.",
        },
    },
    {
        "keywords": ["국채", "금리", "채권", "yield", "bond", "treasury"],
        "term": {
            "id": "t_bond",
            "category": "금융 · 채권",
            "title": "국채 금리와 채권 가격",
            "sub": "서로 반대로 움직이는 시소 관계",
            "meaning": "국채 가격이 떨어지면 수익률(금리)이 올라가고, 가격이 오르면 금리가 내려갑니다.",
            "example": "미국 10년물 국채 금리가 급등하면 기업 대출·주택담보대출 금리도 함께 뜁니다.",
        },
        "quiz": {
            "id": "q_bond",
            "question": "채권 시장에서 기존 채권 가격이 하락하면 채권 금리(수익률)는 어떻게 되나요?",
            "options": ["함께 하락한다", "상승한다", "변하지 않는다"],
            "answer": 1,
            "explain": "고정된 이자를 주는 채권을 더 싸게 사면 투자 대비 수익률(금리)이 올라갑니다.",
        },
    },
    {
        "keywords": ["경상수지", "무역", "수출", "수입", "흑자", "적자"],
        "term": {
            "id": "t_ca",
            "category": "무역 · 국제수지",
            "title": "경상수지 (Current Account)",
            "sub": "나라가 해외 거래로 벌고 쓴 돈의 성적표",
            "meaning": "상품 수출입뿐 아니라 관광·운송 서비스, 해외 배당·이자 소득, 송금까지 모두 합친 수지입니다.",
            "example": "반도체 수출 호조로 상품수지가 크게 늘면 한국의 경상수지 흑자 폭도 확대됩니다.",
        },
        "quiz": {
            "id": "q_ca",
            "question": "상품 수출입 외에 여행·운송·해외 배당소득까지 포함하는 국제수지 항목은?",
            "options": ["무역수지", "경상수지", "재정수지"],
            "answer": 1,
            "explain": "경상수지는 상품수지·서비스수지·본원소득수지·이전소득수지를 모두 합한 값입니다.",
        },
    },
    {
        "keywords": ["무역", "관세", "tariff", "trade"],
        "term": {
            "id": "t_tariff",
            "category": "무역 · 정책",
            "title": "관세 (Tariff)",
            "sub": "수입품에 붙이는 국경 세금",
            "meaning": "국내 산업 보호나 세수 확보를 위해 해외에서 들어오는 상품에 부과하는 세금입니다.",
            "example": "관세가 오르면 수입 물가가 올라 자국 소비자 부담과 인플레이션 압력이 커질 수 있습니다.",
        },
        "quiz": {
            "id": "q_tariff",
            "question": "수입품에 높은 관세를 매길 때 자국 소비자에게 흔히 나타나는 영향은?",
            "options": ["수입품 가격이 내려간다", "소비자 가격이 오른다", "무역 상대국과의 갈등이 사라진다"],
            "answer": 1,
            "explain": "관세 부담이 수입업자와 최종 소비자 가격으로 전가되는 경우가 많습니다.",
        },
    },
    {
        "keywords": ["스태그플레이션", "침체", "물가", "stagflation"],
        "term": {
            "id": "t_stag",
            "category": "거시 · 경기",
            "title": "스태그플레이션",
            "sub": "경기는 식는데 물가는 계속 오르는 상황",
            "meaning": "경기 침체(Stagnation)와 물가 상승(Inflation)이 동시에 나타나 정책 대응이 가장 까다로운 국면입니다.",
            "example": "금리를 올리면 경기가 더 죽고, 내리면 물가가 치솟는 딜레마에 빠집니다.",
        },
        "quiz": {
            "id": "q_stag",
            "question": "스태그플레이션을 가장 정확하게 설명한 것은?",
            "options": ["고성장과 저물가의 조합", "경기 침체와 고물가가 동시에 발생", "금리와 환율이 모두 0에 수렴"],
            "answer": 1,
            "explain": "침체(Stagnation)와 인플레이션(Inflation)의 합성어입니다.",
        },
    },
    {
        "keywords": ["디플레이션", "deflation", "물가하락"],
        "term": {
            "id": "t_defl",
            "category": "물가 · 거시",
            "title": "디플레이션 (Deflation)",
            "sub": "물가가 전반적으로 계속 떨어지는 현상",
            "meaning": "상품 가격이 계속 내려갈 것으로 예상해 소비와 투자를 미루면서 경기 침체가 길어지는 악순환입니다.",
            "example": "물가 하락은 언뜻 좋아 보이지만 기업 매출·임금 감소를 불러 부채 부담을 키웁니다.",
        },
        "quiz": {
            "id": "q_defl",
            "question": "디플레이션이 길어질 때 소비자들이 지출을 미루는 이유는?",
            "options": ["내일 사면 더 쌀 것이라 기대해서", "물가가 너무 빨리 올라서", "이자율이 급등해서"],
            "answer": 0,
            "explain": "가격 하락 기대가 퍼지면 소비 지연 → 매출 감소 → 고용 축소 악순환이 발생합니다.",
        },
    },
    {
        "keywords": ["연착륙", "soft landing", "경기"],
        "term": {
            "id": "t_soft",
            "category": "거시 · 경기",
            "title": "연착륙 (Soft Landing)",
            "sub": "충격 없이 물가만 낮추고 경기 유지",
            "meaning": "중앙은행이 금리를 올려 물가를 잡으면서도 대규모 실업이나 경기 침체 없이 경제가 완만히 안착하는 것입니다.",
            "example": "고용이 버티고 물가상승률이 목표(2%)로 서서히 내려오면 연착륙 가능성이 높다고 봅니다.",
        },
        "quiz": {
            "id": "q_soft",
            "question": "중앙은행이 물가를 잡으면서 경기 침체는 피하는 이상적 시나리오는?",
            "options": ["경착륙(Hard Landing)", "연착륙(Soft Landing)", "디플레이션"],
            "answer": 1,
            "explain": "비행기가 부드럽게 착륙하듯 충격 없이 물가 안정과 성장을 모두 지키는 상태입니다.",
        },
    },
    {
        "keywords": ["경착륙", "침체", "recession", "리세션"],
        "term": {
            "id": "t_rec",
            "category": "거시 · 경기",
            "title": "경기 침체 (Recession)",
            "sub": "생산·소비·고용이 광범위하게 위축",
            "meaning": "통상 2개 분기 연속 실질 GDP가 감소하거나 고용·소비가 동반 급감하는 국면을 가리킵니다.",
            "example": "고금리 여파가 기업 투자와 가계 소비를 동시에 꺾으면 경기 침체 우려가 커집니다.",
        },
        "quiz": {
            "id": "q_rec",
            "question": "일반적으로 '기술적 경기 침체'를 가르는 간편 기준은?",
            "options": ["2개 분기 연속 실질 GDP 마이너스 성장", "코스피가 하루 1% 하락", "환율이 10원 상승"],
            "answer": 0,
            "explain": "통상 2분기 연속 실질 GDP가 전기 대비 감소하면 기술적 침체로 부릅니다.",
        },
    },
    {
        "keywords": ["양적완화", "qe", "유동성"],
        "term": {
            "id": "t_qe",
            "category": "통화정책 · 유동성",
            "title": "양적완화 (QE)",
            "sub": "중앙은행이 돈을 풀어 시중 유동성 공급",
            "meaning": "기준금리가 매우 낮아 추가 인하 여력이 없을 때 중앙은행이 국채 등을 대거 사들여 돈을 푸는 정책입니다.",
            "example": "팬데믹 당시 각국 중앙은행의 양적완화는 경기 급락을 막았지만 이후 물가 상승 압력도 키웠습니다.",
        },
        "quiz": {
            "id": "q_qe",
            "question": "양적완화(QE)는 주로 어떤 수단으로 시장에 돈을 공급하나요?",
            "options": ["세금을 인상해 국고로 회수", "중앙은행이 국채·채권을 매입", "기준금리를 대폭 인상"],
            "answer": 1,
            "explain": "중앙은행이 채권을 매입하고 그 대가로 현금을 시장에 공급하는 비전통적 정책입니다.",
        },
    },
    {
        "keywords": ["양적긴축", "qt", "긴축", "테이퍼링"],
        "term": {
            "id": "t_qt",
            "category": "통화정책 · 유동성",
            "title": "양적긴축 (QT)",
            "sub": "풀었던 돈을 다시 회수하는 과정",
            "meaning": "중앙은행이 보유한 채권 만기가 돌아와도 재투자하지 않거나 매각해 시중 유동성을 줄이는 정책입니다.",
            "example": "QT가 진행되면 국채 공급 부담이 커져 장기 금리가 높아질 수 있습니다.",
        },
        "quiz": {
            "id": "q_qt",
            "question": "양적긴축(QT)을 시행하면 시중 유동성은 어떻게 변하나요?",
            "options": ["줄어든다", "폭발적으로 늘어난다", "법적으로 동결된다"],
            "answer": 0,
            "explain": "중앙은행이 보유자산을 축소하면서 시장에 풀렸던 돈이 회수됩니다.",
        },
    },
    {
        "keywords": ["점도표", "dot", "금리전망"],
        "term": {
            "id": "t_dot",
            "category": "통화정책 · 미국",
            "title": "점도표 (Dot Plot)",
            "sub": "연준 위원들이 찍는 미래 금리 예상표",
            "meaning": "FOMC 위원들이 익명으로 향후 기준금리 적정 수준을 점으로 표시한 분포도입니다.",
            "example": "점도표 중간값이 올라가면 시장이 예상했던 금리 인하 시점이 뒤로 밀립니다.",
        },
        "quiz": {
            "id": "q_dot",
            "question": "연준의 점도표(Dot Plot)에서 점 하나가 뜻하는 것은?",
            "options": ["미국 주(State) 하나", "FOMC 위원 1명의 기준금리 전망", "글로벌 은행 1곳의 주가"],
            "answer": 1,
            "explain": "각 FOMC 위원이 예상하는 연도별 기준금리 적정 수준을 점으로 찍은 것입니다.",
        },
    },
    {
        "keywords": ["모기지", "주담대", "주택", "부동산", "대출"],
        "term": {
            "id": "t_mtg",
            "category": "부동산 · 금융",
            "title": "모기지 (주택담보대출)",
            "sub": "집을 담보로 장기간 빌리는 대출",
            "meaning": "주택 구매 시 집을 담보로 제공하고 원리금을 장기간 나눠 갚는 대출로, 금리에 매우 민감합니다.",
            "example": "미국 30년 고정 모기지 금리가 6~7%대에 머물면 주택 거래가 둔화됩니다.",
        },
        "quiz": {
            "id": "q_mtg",
            "question": "모기지(주택담보대출) 금리가 크게 오를 때 일반적으로 나타나는 현상은?",
            "options": ["대출 이자 부담이 커져 거래가 위축", "집을 사려는 수요가 폭증", "전세·월세 시장이 즉시 사라짐"],
            "answer": 0,
            "explain": "월 상환 부담이 커져 주택 매수 심리와 거래량이 둔화되는 경향이 있습니다.",
        },
    },
    {
        "keywords": ["실질임금", "임금", "월급", "고용"],
        "term": {
            "id": "t_rwage",
            "category": "노동 · 소득",
            "title": "실질임금 (Real Wage)",
            "sub": "물가를 뺀 진짜 구매력 기준 월급",
            "meaning": "명목 월급에서 물가상승률을 반영해 실제로 살 수 있는 재화·서비스 양을 뜻합니다.",
            "example": "월급이 3% 올랐어도 물가가 4% 올랐다면 실질임금은 오히려 1% 줄어든 셈입니다.",
        },
        "quiz": {
            "id": "q_rwage",
            "question": "명목임금이 4% 올랐는데 물가상승률이 5%였다면 실질임금은?",
            "options": ["약 1% 감소", "약 9% 증가", "변동 없음"],
            "answer": 0,
            "explain": "물가가 임금보다 빠르게 오르면 구매력 기준 실질임금은 감소합니다.",
        },
    },
    {
        "keywords": ["재정", "예산", "국회", "budget", "부채"],
        "term": {
            "id": "t_fiscal",
            "category": "정부 · 정책",
            "title": "재정정책 (Fiscal Policy)",
            "sub": "정부가 세금과 예산으로 경기를 조절",
            "meaning": "중앙은행의 통화정책과 달리, 정부가 세율 조정과 공공지출로 경기를 부양하거나 진정시키는 정책입니다.",
            "example": "정부가 인프라 투자를 늘리는 확장적 재정은 경기를 살리지만 국가부채 부담을 키울 수 있습니다.",
        },
        "quiz": {
            "id": "q_fiscal",
            "question": "다음 중 중앙은행이 아닌 '정부'가 직접 실행하는 정책 수단은?",
            "options": ["기준금리 결정", "세금 조정과 정부 예산 지출", "양적완화(QE)"],
            "answer": 1,
            "explain": "세금과 예산은 정부의 재정정책이고, 기준금리·QE는 중앙은행의 통화정책입니다.",
        },
    },
    {
        "keywords": ["환헤지", "헤지", "hedge", "etf"],
        "term": {
            "id": "t_hedge",
            "category": "투자 · 외환",
            "title": "환헤지 (FX Hedge)",
            "sub": "환율 변동 위험을 미리 막아두는 장치",
            "meaning": "해외 투자 시 환율이 급변해 수익이 줄어드는 것을 막기 위해 환율을 고정해 두는 전략입니다.",
            "example": "환헤지형 ETF((H))는 원화 강세(환율 하락) 구간에서 환차손을 방어하는 데 유리합니다.",
        },
        "quiz": {
            "id": "q_hedge",
            "question": "해외주식 ETF 이름 뒤의 '(H)' 표시가 의미하는 것은?",
            "options": ["고배당(High Dividend)", "환헤지(Hedge) 적용", "수수료 면제"],
            "answer": 1,
            "explain": "(H)는 환율 변동 영향을 줄이는 환헤지 상품을 뜻합니다.",
        },
    },
    {
        "keywords": ["신용등급", "등급", "credit", "무디스", "s&p"],
        "term": {
            "id": "t_rating",
            "category": "금융 · 국가신인도",
            "title": "국가신용등급",
            "sub": "한 나라의 빚 상환 능력을 매긴 점수",
            "meaning": "국제 신용평가사(S&P·무디스·피치)가 국가의 경제 체력과 채무 상환 능력을 등급으로 표시한 것입니다.",
            "example": "신용등급이 하락하면 해외에서 자금을 빌릴 때 더 높은 이자를 내야 합니다.",
        },
        "quiz": {
            "id": "q_rating",
            "question": "국가신용등급이 강등되면 일반적으로 나타나는 결과는?",
            "options": ["국채 발행 금리(차입 비용) 상승", "무조건 주가 급등", "외환보유액 자동 증가"],
            "answer": 0,
            "explain": "위험도가 높아진 것으로 평가되어 투자자들이 더 높은 이자(금리)를 요구합니다.",
        },
    },
    {
        "keywords": ["기준금리", "동결", "인상", "인하", "한은"],
        "term": {
            "id": "t_base_rate",
            "category": "통화정책 · 기초",
            "title": "기준금리 (Policy Rate)",
            "sub": "모든 시중 금리의 출발점이 되는 금리",
            "meaning": "중앙은행이 시중은행과 거래할 때 기준으로 삼는 금리로, 예금·대출·채권 금리에 연쇄적으로 영향을 줍니다.",
            "example": "기준금리가 오르면 예금 이자는 늘지만 대출 이자와 기업 투자 비용도 함께 증가합니다.",
        },
        "quiz": {
            "id": "q_base_rate",
            "question": "중앙은행이 물가를 잡기 위해 기준금리를 인상하는 주된 목적은?",
            "options": ["시중 소비·투자 열기를 식히기 위해", "대출을 더 많이 유도하기 위해", "수입 물가를 올리기 위해"],
            "answer": 0,
            "explain": "금리가 오르면 저축 유인이 커지고 대출·소비가 줄어 물가 상승 압력이 완화됩니다.",
        },
    },
    {
        "keywords": ["장단기", "금리차", "역전", "yield curve"],
        "term": {
            "id": "t_invert",
            "category": "채권 · 경기선행",
            "title": "장단기 금리 역전",
            "sub": "단기 금리가 장기 금리보다 높아진 현상",
            "meaning": "보통 길게 빌려주면 이자가 더 높지만, 향후 경기 둔화를 예상하면 장기 금리가 더 낮아집니다.",
            "example": "미국 10년물 금리가 2년물 금리보다 낮아지면 시장이 침체 신호로 경계합니다.",
        },
        "quiz": {
            "id": "q_invert",
            "question": "정상적인 채권 시장에서 만기 2년물과 10년물 중 일반적으로 금리가 더 높은 쪽은?",
            "options": ["10년물(장기)", "2년물(단기)", "항상 동일"],
            "answer": 0,
            "explain": "만기가 길수록 불확실성이 크기 때문에 정상 상황에서는 장기 금리가 더 높습니다.",
        },
    },
    {
        "keywords": ["pmi", "제조업", "기업", "수주"],
        "term": {
            "id": "t_pmi",
            "category": "경기지표 · 기업",
            "title": "PMI (구매관리자지수)",
            "sub": "50 기준으로 보는 제조업·서비스업 체감",
            "meaning": "기업 구매 담당자들에게 신규 주문·생산·고용을 조사해 산출하며, 50 이상이면 확장, 미만이면 위축입니다.",
            "example": "중국 제조업 PMI가 50 아래로 내려가면 원자재·수출 경기 둔화 신호로 해석합니다.",
        },
        "quiz": {
            "id": "q_pmi",
            "question": "구매관리자지수(PMI)의 경기 확장·위축 기준선은?",
            "options": ["0", "50", "100"],
            "answer": 1,
            "explain": "PMI는 50을 기준으로 초과하면 경기 확장, 미만이면 위축을 뜻합니다.",
        },
    },
    {
        "keywords": ["실업률", "고용", "일자리", "nonfarm"],
        "term": {
            "id": "t_unemp",
            "category": "노동 · 미국",
            "title": "실업률과 고용지표",
            "sub": "경제의 체력을 보여주는 대표 지표",
            "meaning": "일할 의사가 있는 경제활동인구 중 일자리를 못 구한 비율로, 미국 비농업 고용지표와 함께 시장의 핵심 변수입니다.",
            "example": "고용이 너무 뜨거우면 임금 상승 → 물가 재상승 우려로 금리 인하가 늦어질 수 있습니다.",
        },
        "quiz": {
            "id": "q_unemp",
            "question": "미국 실업률을 계산할 때 구직 활동을 아예 포기한 사람은?",
            "options": ["실업자에 포함", "경제활동인구에서 제외", "취업자에 포함"],
            "answer": 1,
            "explain": "구직단념자는 비경제활동인구로 분류돼 공식 실업률 통계에서 빠집니다.",
        },
    },
    {
        "keywords": ["반도체", "ai", "수출", "테크"],
        "term": {
            "id": "t_capex",
            "category": "기업 · 투자",
            "title": "설비투자 (CAPEX)",
            "sub": "기업이 미래 성장을 위해 공장·장비에 쓰는 돈",
            "meaning": "데이터센터·반도체 공장·기계 등 장기 자산을 늘리기 위해 지출하는 자본적 지출입니다.",
            "example": "AI 데이터센터 CAPEX가 급증하면 메모리 반도체 수요와 관련 수출이 크게 늘어납니다.",
        },
        "quiz": {
            "id": "q_capex",
            "question": "기업이 공장 증설이나 AI 서버 구매에 쓰는 장기 투자를 일컫는 약어는?",
            "options": ["CAPEX", "CPI", "FX"],
            "answer": 0,
            "explain": "CAPEX는 Capital Expenditure(자본적 지출)의 약자입니다.",
        },
    },
    {
        "keywords": ["달러인덱스", "dxy", "달러"],
        "term": {
            "id": "t_dxy",
            "category": "외환 · 글로벌",
            "title": "달러 인덱스 (DXY)",
            "sub": "주요 6개 통화 대비 달러의 종합 체력",
            "meaning": "유로·엔·파운드 등 주요 6개 통화 바구니와 비교해 미국 달러의 상대 가치를 수치화한 지수입니다.",
            "example": "DXY가 상승하면 신흥국 통화가 전반적으로 약세를 보이고 원자재 가격에 부담을 줍니다.",
        },
        "quiz": {
            "id": "q_dxy",
            "question": "달러 인덱스(DXY)가 크게 상승했다는 뜻은?",
            "options": ["주요 통화 대비 달러 가치가 강세", "달러 가치가 급락", "금값이 고정됨"],
            "answer": 0,
            "explain": "유로·엔 등 6개 주요 통화 대비 달러의 상대적 강도를 나타냅니다.",
        },
    },
    {
        "keywords": ["유가", "원유", "opec", "에너지", "oil"],
        "term": {
            "id": "t_oil",
            "category": "원자재 · 물가",
            "title": "국제유가와 비용인상 인플레이션",
            "sub": "기름값이 오르면 모든 물건의 운송비도 상승",
            "meaning": "원유 가격이 급등하면 전기·물류·플라스틱 등 생산 원가가 연쇄적으로 올라 물가를 밀어 올립니다.",
            "example": "중동 지정학 리스크로 유가가 뛰면 한국처럼 원유를 전량 수입하는 나라의 무역수지가 압박받습니다.",
        },
        "quiz": {
            "id": "q_oil",
            "question": "국제유가 급등이 소비자 물가 전반을 밀어 올리는 현상은?",
            "options": ["비용인상 인플레이션", "수요부족 디플레이션", "양적완화"],
            "answer": 0,
            "explain": "원자재·에너지 가격 상승으로 생산 비용이 커져 가격이 오르는 현상입니다.",
        },
    },
    {
        "keywords": ["복리", "이자", "저축", "수익률"],
        "term": {
            "id": "t_compound",
            "category": "금융 · 기초",
            "title": "복리 효과 (Compounding)",
            "sub": "이자가 다시 이자를 낳는 눈덩이 효과",
            "meaning": "원금뿐 아니라 누적된 이자에도 이자가 붙어 시간이 지날수록 자산 증가 속도가 빨라지는 원리입니다.",
            "example": "연 7.2% 복리로 투자하면 '72의 법칙'에 따라 약 10년 만에 원금이 2배가 됩니다.",
        },
        "quiz": {
            "id": "q_compound",
            "question": "'72의 법칙'에 따르면 연 6% 복리로 원금이 2배가 되는 데 걸리는 기간은?",
            "options": ["약 6년", "약 12년", "약 18년"],
            "answer": 1,
            "explain": "72 ÷ 6(%) = 12년으로 어림할 수 있습니다.",
        },
    },
]


def http_get(url: str, timeout: int = 12) -> bytes:
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def clean_text(raw: str) -> str:
    txt = html.unescape(raw or "")
    txt = re.sub(r"<[^>]+>", " ", txt)
    txt = re.sub(r"\s+", " ", txt).strip()
    return txt


def strip_trailing_outlet(title: str) -> str:
    """Google News RSS 제목 끝에 붙은 ' - CNN', ' - The New York Times' 등 접미사 제거."""
    cleaned = clean_text(title)
    cleaned = TRAILING_OUTLET_RE.sub("", cleaned).strip()
    # 혹시 사전에 없는 매체명이 " - 짧은매체명" 형태로 남아 있고 Google News 패턴이면 안전하게 제거
    if " - " in cleaned:
        left, right = cleaned.rsplit(" - ", 1)
        if len(left) >= 18 and 2 <= len(right) <= 32 and "." not in right[:3]:
            cleaned = left.strip()
    return cleaned


def clean_summary(desc: str, title: str) -> str:
    txt = strip_trailing_outlet(desc)
    # Google News description은 종종 제목과 매체명을 그대로 반복함
    if not txt or txt.lower() == title.lower():
        return title
    if txt.lower().startswith(title.lower()):
        rem = txt[len(title):].strip(" -–—|·:")
        if len(rem) < 12:
            return title
        txt = rem
    return txt[:260]


def has_hangul(text: str) -> bool:
    return bool(re.search(r"[가-힣]", text or ""))


def looks_korean(text: str) -> bool:
    if not text:
        return True
    hangul = len(re.findall(r"[가-힣]", text))
    alpha = len(re.findall(r"[A-Za-z]", text))
    return hangul >= 4 and hangul >= alpha * 0.4


def translate_to_ko(text: str, src_lang: str = "auto") -> tuple[str, bool, str]:
    """
    3단계 한국어 번역 체인:
      1) deep-translator (GoogleTranslator)
      2) Google Translate 비공식 gtx 엔드포인트
      3) MyMemory 무료 API
    반환: (번역문, 성공여부, 사용된 백엔드명)
    """
    text = clean_text(text)
    if not text:
        return "", False, "empty"
    if src_lang == "ko" or looks_korean(text):
        return text, True, "already_ko"

    short = text[:450]
    errors: list[str] = []

    # 1차: deep-translator (GitHub Actions에서 pip install deep-translator로 설치)
    if DeepGoogleTranslator is not None:
        try:
            tr = DeepGoogleTranslator(source="auto", target="ko").translate(short)
            tr = clean_text(tr)
            if tr and has_hangul(tr):
                return tr, True, "deep_translator"
            errors.append("deep_translator:no_hangul")
        except Exception as exc:
            errors.append(f"deep_translator:{exc}")

    # 2차: Google Translate 비공식 gtx 엔드포인트
    try:
        q = urllib.parse.urlencode({"client": "gtx", "sl": "auto", "tl": "ko", "dt": "t", "q": short})
        url = f"https://translate.googleapis.com/translate_a/single?{q}"
        payload = json.loads(http_get(url, timeout=10).decode("utf-8"))
        translated = clean_text("".join(seg[0] for seg in payload[0] if seg and seg[0]))
        if translated and has_hangul(translated):
            return translated, True, "gtx"
        errors.append("gtx:no_hangul")
    except Exception as exc:
        errors.append(f"gtx:{exc}")

    # 3차: MyMemory 무료 폴백
    mm_src = {"en": "en", "ja": "ja", "fr": "fr", "zh": "zh-CN"}.get(src_lang, "en")
    try:
        q = urllib.parse.urlencode({"q": short[:350], "langpair": f"{mm_src}|ko"})
        url = f"https://api.mymemory.translated.net/get?{q}"
        payload = json.loads(http_get(url, timeout=10).decode("utf-8"))
        translated = clean_text(payload.get("responseData", {}).get("translatedText", ""))
        if translated and "MYMEMORY WARNING" not in translated.upper() and has_hangul(translated):
            return translated, True, "mymemory"
        errors.append("mymemory:no_hangul")
    except Exception as exc:
        errors.append(f"mymemory:{exc}")

    print(f"[TR WARN] 번역 실패 ({' | '.join(errors)}): {short[:70]}")
    return text, False, "failed"


def parse_pub_date(raw_date: str) -> dt.datetime | None:
    raw_date = (raw_date or "").strip()
    if not raw_date:
        return None
    # RFC 2822 (RSS pubDate)
    try:
        parsed = email.utils.parsedate_to_datetime(raw_date)
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=dt.timezone.utc)
        return parsed.astimezone(KST)
    except Exception:
        pass
    # ISO 8601 (Atom updated / RDF dc:date)
    try:
        iso = raw_date.replace("Z", "+00:00")
        parsed = dt.datetime.fromisoformat(iso)
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=dt.timezone.utc)
        return parsed.astimezone(KST)
    except Exception:
        return None


def parse_rss_items(
    xml_bytes: bytes,
    max_items: int,
    now_kst: dt.datetime,
    max_age_days: int = MAX_AGE_DAYS,
) -> tuple[list[dict], int]:
    """RSS/Atom/RDF에서 항목을 파싱하고 오래된 기사(max_age_days 초과)를 엄격히 제외."""
    root = ET.fromstring(xml_bytes)
    cutoff = now_kst - dt.timedelta(days=max_age_days)
    items: list[dict] = []
    skipped_stale = 0

    for elem in root.iter():
        tag = elem.tag.split("}")[-1].lower()
        if tag not in ("item", "entry"):
            continue
        title = ""
        desc = ""
        link = ""
        pub_raw = ""
        for child in elem:
            ct = child.tag.split("}")[-1].lower()
            if ct == "title" and not title:
                title = strip_trailing_outlet(child.text or "")
            elif ct in ("description", "summary") and not desc:
                desc = clean_text(child.text or "")
            elif ct == "link" and not link:
                link = (child.text or "").strip() or child.attrib.get("href", "").strip()
            elif ct in ("pubdate", "updated", "published", "date") and not pub_raw:
                pub_raw = (child.text or "").strip()

        if not title or not link:
            continue

        pub_dt = parse_pub_date(pub_raw)
        if pub_dt is None:
            skipped_stale += 1
            continue
        if pub_dt < cutoff:
            skipped_stale += 1
            continue

        items.append({
            "title": title,
            "summary": clean_summary(desc, title),
            "link": link,
            "date": pub_dt.strftime("%Y-%m-%d"),
            "pub_ts": pub_dt.timestamp(),
        })

    items.sort(key=lambda x: x["pub_ts"], reverse=True)
    return items[:max_items], skipped_stale


def fetch_fx_rates(prev_fx: dict) -> tuple[dict, str]:
    """USD 기준 KRW/JPY/CNY/THB 환율을 조회해 1일 변동폭과 함께 반환."""
    rates = None
    source_label = ""

    try:
        raw = json.loads(http_get("https://open.er-api.com/v6/latest/USD", timeout=10).decode("utf-8"))
        r = raw.get("rates", {})
        if all(k in r for k in ("KRW", "JPY", "CNY", "THB")):
            rates = r
            source_label = "open.er-api.com"
    except Exception as exc:
        print(f"[FX WARN] open.er-api.com 실패: {exc}")

    if not rates:
        try:
            raw = json.loads(
                http_get("https://api.frankfurter.app/latest?from=USD&to=KRW,JPY,CNY,THB", timeout=10).decode("utf-8")
            )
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


def select_daily_terms_and_quiz(today_str: str, headlines_text: str) -> tuple[list[dict], list[dict]]:
    """오늘 헤드라인 키워드와 매칭되는 용어를 우선하되, KST 날짜 시드로 매일 3개씩 순환."""
    hl_lower = headlines_text.lower()
    scored = []
    for idx, entry in enumerate(TERMS_QUIZ_BANK):
        score = sum(1 for kw in entry["keywords"] if kw.lower() in hl_lower)
        # 날짜별 고정 해시로 매일 자연스럽게 다른 조합이 나오도록 타이브레이킹
        tie = int(hashlib.sha256(f"{today_str}:{entry['term']['id']}".encode("utf-8")).hexdigest()[:8], 16)
        scored.append((score, tie, idx, entry))

    scored.sort(key=lambda x: (-x[0], x[1]))
    chosen = [x[3] for x in scored[:3]]
    daily_terms = [c["term"] for c in chosen]
    daily_quiz = []
    for num, c in enumerate(chosen, 1):
        q = dict(c["quiz"])
        q["question"] = f"{num}. {q['question']}"
        daily_quiz.append(q)
    return daily_terms, daily_quiz


def main() -> None:
    now_kst = dt.datetime.now(KST)
    today_str = now_kst.strftime("%Y-%m-%d")
    stamp = now_kst.strftime("%Y-%m-%d %H:%M KST")

    print(f"[START] {stamp} | deep_translator={'OK' if DeepGoogleTranslator else 'MISSING'}")

    with open(OUT_PATH, "r", encoding="utf-8") as f:
        data = json.load(f)

    # 1. 환율 갱신 + 10년 차트 최신 연월 반영
    new_fx, fx_src = fetch_fx_rates(data.get("fxRates", {}))
    data["fxRates"] = new_fx
    data["fxSource"] = fx_src
    data["fxUpdatedAt"] = stamp
    data["fxHistory10Y"] = update_fx_history(data.get("fxHistory10Y", {}), new_fx, now_kst)
    print(
        f"[FX] ({fx_src}) USD={new_fx['USD']['krwPerUnit']:.2f}, "
        f"100JPY={new_fx['JPY']['krwPerUnit']*100:.2f}, "
        f"CNY={new_fx['CNY']['krwPerUnit']:.2f}, THB={new_fx['THB']['krwPerUnit']:.2f}"
    )

    # 2. 7개국 주요 이슈 RSS 수집 + 오래된 기사 차단 + 해외 기사 한국어 번역
    prev_by_region: dict[str, list[dict]] = {}
    for item in data.get("socialIssues", []):
        r = item.get("region", "")
        if r in TARGET_COUNTS:
            prev_by_region.setdefault(r, []).append(item)

    merged_social: list[dict] = []
    total_foreign = 0
    translated_count = 0
    stale_total = 0

    for region in ("kr", "us", "jp", "th", "cn", "jo", "fr"):
        target = TARGET_COUNTS[region]
        region_items: list[dict] = []
        seen_titles: set[str] = set()

        for src in SOCIAL_RSS_GROUPS[region]:
            fetched = []
            used_name = src["sourceName"]
            candidates = [(src["url"], src["sourceName"])]
            if src.get("fallback_url"):
                candidates.append((src["fallback_url"], src.get("fallback_name") or src["sourceName"]))

            for candidate_url, candidate_name in candidates:
                try:
                    raw_xml = http_get(candidate_url, timeout=14)
                    items, skipped = parse_rss_items(raw_xml, max_items=src["limit"] * 2, now_kst=now_kst)
                    stale_total += skipped
                    if skipped:
                        print(f"[STALE SKIP] {region}/{candidate_name}: 오래된/날짜없음 {skipped}건 제외")
                    if items:
                        fetched = items
                        used_name = candidate_name
                        break
                except Exception as exc:
                    print(f"[RSS WARN] {region}/{candidate_name}: {exc}")

            added_for_src = 0
            for it in fetched:
                if added_for_src >= src["limit"]:
                    break
                title_orig = it["title"]
                if title_orig in seen_titles:
                    continue
                seen_titles.add(title_orig)

                if region == "kr":
                    title_ko, summary_ko = title_orig, it["summary"]
                else:
                    total_foreign += 1
                    title_ko, ok1, back1 = translate_to_ko(title_orig, src_lang=src.get("lang", "auto"))
                    summary_ko, ok2, _ = (
                        (title_ko, ok1, back1)
                        if it["summary"] == title_orig
                        else translate_to_ko(it["summary"], src_lang=src.get("lang", "auto"))
                    )
                    if ok1 and has_hangul(title_ko):
                        translated_count += 1
                    time.sleep(0.12)

                region_items.append({
                    "region": region,
                    "flag": src["flag"],
                    "regionLabel": src["regionLabel"],
                    "category": src["category"],
                    "date": it["date"],  # 실제 원 기사 날짜 보존
                    "title": title_ko,
                    "titleOriginal": title_orig if region != "kr" else "",
                    "summary": summary_ko,
                    "sourceName": used_name,
                    "sourceUrl": it["link"],
                })
                added_for_src += 1

        if len(region_items) < target:
            need = target - len(region_items)
            existing = {x["title"] for x in region_items}
            for prev_item in prev_by_region.get(region, []):
                if prev_item["title"] not in existing:
                    region_items.append(prev_item)
                    if len(region_items) >= target:
                        break
            print(f"[FILL] {region}: 새 RSS 부족분 {need}건을 기존 스냅샷으로 보충 (최종 {len(region_items)}건)")
        else:
            region_items = region_items[:target]
            print(f"[OK] {region}: {len(region_items)}건 최신 수집 완료")

        merged_social.extend(region_items)

    # 3. 오늘의 경제 용어 & 퀴즈 3개 매일 자동 회전
    headlines_blob = " ".join(x.get("title", "") + " " + x.get("summary", "") for x in merged_social)
    daily_terms, daily_quiz = select_daily_terms_and_quiz(today_str, headlines_blob)
    data["dailyTerms"] = daily_terms
    data["dailyQuiz"] = daily_quiz
    data["termsUpdatedAt"] = today_str

    data["socialIssues"] = merged_social
    data["updatedAt"] = stamp

    with open(OUT_PATH, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

    print(
        f"[DONE] {stamp} | socialIssues={len(merged_social)} | "
        f"translated={translated_count}/{total_foreign} | stale_skipped={stale_total} | "
        f"dailyTerms={[t['title'] for t in daily_terms]}"
    )


if __name__ == "__main__":
    main()
