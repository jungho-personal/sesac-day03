#!/usr/bin/env python3
"""AI타임스 전체 기사 목록(제목, 날짜, 기자, 링크)을 수집해 CSV로 저장한다.

분석 결과 (Playwright로 확인):
- 1쪽: /news/articleList.html?view_type=sm 의 서버 렌더링 HTML.
  내부 API는 page=1 요청을 "정상적인 접근이 아닙니다." 로 거부한다.
  HTML의 날짜는 "MM-dd HH:mm" 형식이라 연도는 현재 시각(KST) 기준으로 보정한다.
- 2쪽 이후: '더보기' 버튼이 호출하는 내부 API
  /news/ajaxArticlePaging.php?total=..&list_per_page=20&page_per_page=10&page=N&view_type=sm&box_idxno=0
  JSON 응답의 approve_date 가 화면에 보이는 날짜/시간과 같다.

재실행 시 CSV에 이미 있는 링크는 건너뛰고, 쪽마다 바로 저장하므로
중간에 멈춰도 그때까지 모은 데이터는 남는다. 표준 라이브러리만 사용한다.
"""

from __future__ import annotations

import csv
import html
import http.cookiejar
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from html.parser import HTMLParser
from pathlib import Path

BASE_URL = "https://www.aitimes.com"
LIST_URL = f"{BASE_URL}/news/articleList.html?view_type=sm"
API_URL = f"{BASE_URL}/news/ajaxArticlePaging.php"
ARTICLE_URL = f"{BASE_URL}/news/articleView.html?idxno={{}}"

MAX_PAGES = 10          # 목록은 최대 10쪽까지만 넘긴다.
PER_PAGE = 20
REQUEST_DELAY = 1.0     # 요청마다 1초 간격

CSV_PATH = Path(__file__).resolve().parent / "news_aitimes.csv"
FIELDS = ["제목", "날짜", "기자", "링크"]

KST = timezone(timedelta(hours=9))
HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "ko-KR,ko;q=0.9",
}

_last_request = 0.0
# 목록 페이지에서 받은 세션 쿠키를 API 요청에도 보내야 정상 응답한다.
_opener = urllib.request.build_opener(
    urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar())
)


def fetch(url: str, *, ajax: bool = False) -> str:
    """요청 사이에 최소 REQUEST_DELAY 초를 두고 GET 한다."""
    global _last_request
    wait = REQUEST_DELAY - (time.monotonic() - _last_request)
    if wait > 0:
        time.sleep(wait)
    headers = dict(HEADERS)
    if ajax:
        headers["X-Requested-With"] = "XMLHttpRequest"
        headers["Accept"] = "application/json, text/javascript, */*; q=0.01"
        headers["Referer"] = LIST_URL
    req = urllib.request.Request(url, headers=headers)
    try:
        with _opener.open(req, timeout=20) as resp:
            charset = resp.headers.get_content_charset() or "utf-8"
            return resp.read().decode(charset, errors="replace")
    finally:
        _last_request = time.monotonic()


def article_link(idxno: str) -> str:
    return ARTICLE_URL.format(idxno)


def clean_text(text: str) -> str:
    # &apos; 처럼 두 번 이스케이프된 경우까지 풀고 공백을 정리한다.
    text = html.unescape(html.unescape(text or ""))
    return re.sub(r"\s+", " ", text).strip()


# ---------- 1쪽: HTML ----------

class FirstPageParser(HTMLParser):
    """li.altlist-webzine-item 안의 제목/링크/기자/날짜를 뽑는다."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.items: list[dict] = []
        self._item: dict | None = None
        self._li_depth = 0
        self._in_subject = False
        self._in_subject_a = False
        self._in_info = False
        self._buf: list[str] = []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        cls = (a.get("class") or "").split()
        if tag == "li":
            if self._item is not None:
                self._li_depth += 1
            elif "altlist-webzine-item" in cls:
                self._item = {"title": "", "href": "", "info": []}
                self._li_depth = 1
            return
        if self._item is None:
            return
        if tag == "h2" and "altlist-subject" in cls:
            self._in_subject = True
        elif tag == "a" and self._in_subject:
            self._in_subject_a = True
            self._item["href"] = a.get("href", "")
            self._buf = []
        elif tag == "div" and "altlist-info-item" in cls:
            self._in_info = True
            self._buf = []

    def handle_endtag(self, tag):
        if self._item is None:
            return
        if tag == "a" and self._in_subject_a:
            self._item["title"] = clean_text("".join(self._buf))
            self._in_subject_a = False
        elif tag == "h2" and self._in_subject:
            self._in_subject = False
        elif tag == "div" and self._in_info:
            self._item["info"].append(clean_text("".join(self._buf)))
            self._in_info = False
        elif tag == "li":
            self._li_depth -= 1
            if self._li_depth == 0:
                self.items.append(self._item)
                self._item = None

    def handle_data(self, data):
        if self._in_subject_a or self._in_info:
            self._buf.append(data)


SHORT_DATE = re.compile(r"^(\d{2})-(\d{2}) (\d{2}):(\d{2})$")


def with_year(short: str, now: datetime) -> str:
    """'MM-dd HH:mm' 에 연도를 붙인다. 미래 시각이 되면 작년으로 본다."""
    m = SHORT_DATE.match(short)
    if not m:
        return ""
    month, day, hour, minute = map(int, m.groups())
    dt = datetime(now.year, month, day, hour, minute, tzinfo=KST)
    if dt > now + timedelta(days=1):
        dt = dt.replace(year=now.year - 1)
    return dt.strftime("%Y-%m-%d %H:%M")


def parse_first_page(page_html: str) -> tuple[list[dict], int]:
    total_match = re.search(r"[?&](?:amp;)?total=(\d+)", page_html)
    total = int(total_match.group(1)) if total_match else 0

    parser = FirstPageParser()
    parser.feed(page_html)
    now = datetime.now(KST)

    rows = []
    for item in parser.items:
        idx = re.search(r"idxno=(\d+)", item["href"])
        if not idx or not item["title"]:
            continue
        info = item["info"]
        date_short = next((v for v in info if SHORT_DATE.match(v)), "")
        others = [v for v in info if v != date_short]
        # info 순서: [섹션, 기자, 날짜]
        reporter = others[-1] if len(others) >= 2 else next(
            (v for v in others if "기자" in v), "")
        rows.append({
            "제목": item["title"],
            "날짜": with_year(date_short, now),
            "기자": reporter,
            "링크": article_link(idx.group(1)),
        })
    return rows, total


# ---------- 2쪽 이후: 내부 API ----------

def api_page(page: int, total: int) -> list[dict]:
    query = urllib.parse.urlencode({
        "total": total,
        "list_per_page": PER_PAGE,
        "page_per_page": 10,
        "page": page,
        "view_type": "sm",
        "box_idxno": 0,
    })
    payload = json.loads(fetch(f"{API_URL}?{query}", ajax=True))
    if payload.get("result") != "success":
        raise RuntimeError(f"API 오류(page={page}): {payload.get('msg')}")

    rows = []
    for d in payload.get("data") or []:
        idxno = str(d.get("idxno", "")).strip()
        if not idxno:
            continue
        raw_date = d.get("approve_date") or d.get("reg_date") or ""
        rows.append({
            "제목": clean_text(d.get("title", "")),
            "날짜": raw_date[:16],  # 'yyyy-MM-dd HH:mm:ss' -> 'yyyy-MM-dd HH:mm'
            "기자": clean_text(d.get("user_name", "")),
            "링크": article_link(idxno),
        })
    return rows


# ---------- CSV ----------

def load_existing() -> list[dict]:
    if not CSV_PATH.exists():
        return []
    with CSV_PATH.open("r", encoding="utf-8-sig", newline="") as f:
        return [{k: r.get(k, "") for k in FIELDS} for r in csv.DictReader(f)]


def append_rows(rows: list[dict]) -> None:
    """쪽마다 바로 추가 저장해서 중간에 멈춰도 데이터가 남게 한다."""
    new_file = not CSV_PATH.exists() or CSV_PATH.stat().st_size == 0
    # BOM(utf-8-sig)은 파일 맨 앞에 한 번만 쓴다.
    encoding = "utf-8-sig" if new_file else "utf-8"
    with CSV_PATH.open("a", encoding=encoding, newline="") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDS, quoting=csv.QUOTE_ALL)
        if new_file:
            writer.writeheader()
        writer.writerows(rows)


def rewrite_sorted(rows: list[dict]) -> None:
    """마지막에 링크 기준 중복을 한 번 더 걸러내고 최신순으로 다시 쓴다."""
    unique: dict[str, dict] = {}
    for r in rows:
        unique.setdefault(r["링크"], r)
    ordered = sorted(unique.values(), key=lambda r: (r["날짜"], r["링크"]), reverse=True)
    tmp = CSV_PATH.with_suffix(".csv.tmp")
    with tmp.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDS, quoting=csv.QUOTE_ALL)
        writer.writeheader()
        writer.writerows(ordered)
    os.replace(tmp, CSV_PATH)


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    existing = load_existing()
    seen = {r["링크"] for r in existing}
    print(f"기존 수집 {len(existing)}건, 저장 위치: {CSV_PATH}")

    added_total = 0
    total = 0
    for page in range(1, MAX_PAGES + 1):
        try:
            if page == 1:
                rows, total = parse_first_page(fetch(LIST_URL))
                if not total:
                    raise RuntimeError("전체 기사 수(total)를 찾지 못했습니다.")
            else:
                if (page - 1) * PER_PAGE >= total:
                    print("마지막 쪽에 도달했습니다.")
                    break
                rows = api_page(page, total)
        except Exception as exc:  # 네트워크/파싱 오류 시 지금까지 저장한 것은 유지
            print(f"{page}쪽 수집 실패: {exc}. 다시 실행하면 이어서 수집합니다.")
            return 1

        new_rows = []
        for r in rows:
            if r["링크"] in seen:
                continue
            seen.add(r["링크"])
            new_rows.append(r)
        if new_rows:
            append_rows(new_rows)
        added_total += len(new_rows)
        print(f"{page}쪽: {len(rows)}건 중 신규 {len(new_rows)}건 저장")
        if not rows:
            break

    rewrite_sorted(load_existing())
    print(f"완료: 신규 {added_total}건, 총 {len(seen)}건")
    return 0


if __name__ == "__main__":
    sys.exit(main())
