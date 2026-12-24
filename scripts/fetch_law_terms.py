"""법제처 Open API로 용어 사전 후보를 만든다 (용어 사전 1차).

1. 법령 약칭 표(lsAbrv) 한 번 받기 → terms/law_abbrev.csv (대표 이름 + 약칭)
2. 고른 용어마다 법령용어 ↔ 일상용어 연계(lstrmRlt · dlytrmRlt)를 물어 **동의어만** 남기기
   → terms/synonyms_candidates.csv (연관어 · 상위어 · 하위어 · 반의어는 세기만 하고 버림)

키: 환경 변수 또는 .env의 LAW_OC (open.law.go.kr OPEN API 신청 때 정한 인증키, 등록한 IP에서만 됨)
받은 응답은 data/terms/raw/에 저장하고, 있으면 다시 부르지 않는다 (data/는 git 제외).
오류 응답(키 · IP 검증 실패 등은 HTTP 200으로 옴)이나 JSON이 아닌 응답은 저장하지 않고 멈춘다.
파이썬 기본 기능만 쓴다 (새 의존성 없음).

용어 목록 파일: 한 줄에 `용어<TAB>분야` (분야는 없어도 됨, 여러 개면 commerce/finance처럼).

실행 (레포 맨 위에서):
    uv run python scripts/fetch_law_terms.py --abbrev
    uv run python scripts/fetch_law_terms.py --terms data/terms/gold_terms.tsv
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import time
import urllib.parse
import urllib.request
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "terms" / "raw"
OUT = ROOT / "terms"
BASE = "https://www.law.go.kr/DRF/"
HEADER = ["concept", "domain", "name", "relation", "source", "status"]


def law_oc() -> str:
    if os.environ.get("LAW_OC"):
        return os.environ["LAW_OC"]
    env = ROOT / ".env"
    if env.exists():
        for line in env.read_text(encoding="utf-8").splitlines():
            if line.startswith("LAW_OC="):
                return line.split("=", 1)[1].strip()
    return ""  # 저장해 둔 응답만 쓰면 키가 없어도 됨


# 정상 응답의 맨 위 키. "Law"는 찾는 말이 없을 때 오는 정상 응답이다
# ({"Law": "일치하는 일상용어가 없습니다. …"}).
OK_KEYS = {
    "lsAbrv": "LawSearch",
    "lstrmRlt": "lstrmRltService",
    "dlytrmRlt": "dlytrmRltService",
}


def parse(text: str, target: str) -> dict | None:
    """정상 응답이면 dict, 오류 응답이나 JSON이 아니면 None."""
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        return None
    if not isinstance(data, dict) or not ({OK_KEYS[target], "Law"} & data.keys()):
        return None
    return data


def call(oc: str, endpoint: str, target: str, query: str | None = None) -> dict:
    """한 번 받은 응답은 파일로 두고 다시 쓴다. 키는 파일에 남기지 않는다."""
    name = target if query is None else f"{target}__{query}"
    path = RAW / f"{name}.json"
    if path.exists():
        data = parse(path.read_text(encoding="utf-8"), target)
        if data is not None:
            return data
        path.unlink()  # 예전에 저장된 오류 응답은 버리고 다시 받는다
    if not oc:
        raise SystemExit("LAW_OC가 없어요. .env에 LAW_OC=<인증키>를 넣어 주세요.")
    params = {"OC": oc, "target": target, "type": "JSON"}
    if query is not None:
        params["query"] = query
    url = BASE + endpoint + "?" + urllib.parse.urlencode(params)
    with urllib.request.urlopen(url, timeout=30) as r:
        text = r.read().decode("utf-8").replace(oc, "***")
    time.sleep(0.3)  # 과도한 호출 금지 (이용 제한 조건)
    data = parse(text, target)
    if data is None:
        raise SystemExit(
            f"법제처 응답이 정상이 아니에요 ({name}). 저장하지 않고 멈춰요. "
            f"키(LAW_OC)와 등록한 IP를 확인해 주세요.\n{text[:300]}"
        )
    RAW.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return data


def as_list(x) -> list:
    if x is None:
        return []
    return x if isinstance(x, list) else [x]


def write(path: Path, rows: list[list[str]]) -> None:
    seen, uniq = set(), []
    for r in rows:
        if tuple(r) not in seen:
            seen.add(tuple(r))
            uniq.append(r)
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(HEADER)
        w.writerows(uniq)
    print(f"{len(uniq)}줄 → {path.relative_to(ROOT)}")


def abbrev(oc: str) -> None:
    laws = call(oc, "lawSearch.do", "lsAbrv")["LawSearch"]["law"]
    rows = []
    for law in laws:
        full, short = law.get("법령명한글"), law.get("법령약칭명")
        if not full or not short or short == full:
            continue
        concept = f"L-{law['법령ID']}"
        rows.append([concept, "law", full, "대표", "법제처 lsAbrv", "candidate"])
        rows.append([concept, "law", short, "same", "법제처 lsAbrv", "candidate"])
    write(OUT / "law_abbrev.csv", rows)


def synonyms(oc: str, terms_file: Path) -> None:
    terms = []
    for line in terms_file.read_text(encoding="utf-8").splitlines():
        if line.strip():
            term, _, domain = line.partition("\t")
            terms.append((term.strip(), domain.strip() or "general"))
    rows, relations = [], Counter()
    for i, (term, domain) in enumerate(terms, 1):
        found = []
        lt = call(oc, "lawService.do", "lstrmRlt", term).get("lstrmRltService", {})
        for item in as_list(lt.get("법령용어")):
            for rel in as_list(item.get("연계용어")):
                found.append(
                    (
                        item.get("법령용어명", term),
                        rel.get("일상용어명"),
                        rel.get("용어관계"),
                        "lstrmRlt",
                    )
                )
        dt = call(oc, "lawService.do", "dlytrmRlt", term).get("dlytrmRltService", {})
        for item in as_list(dt.get("일상용어")):
            for rel in as_list(item.get("연계용어")):
                found.append(
                    (
                        item.get("일상용어명", term),
                        rel.get("법령용어명"),
                        rel.get("용어관계"),
                        "dlytrmRlt",
                    )
                )
        for head, other, rel, src in found:
            relations[rel] += 1
            if rel == "동의어" and head and other and head != other:
                concept = f"T-{head}"
                rows.append(
                    [concept, domain, head, "대표", f"법제처 {src}", "candidate"]
                )
                rows.append(
                    [concept, domain, other, "same", f"법제처 {src}", "candidate"]
                )
        if i % 50 == 0:
            print(f"{i}/{len(terms)}", flush=True)
    print("용어", len(terms), "관계", dict(relations))
    write(OUT / "synonyms_candidates.csv", rows)


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--abbrev", action="store_true", help="법령 약칭 표 받기")
    p.add_argument(
        "--terms", type=Path, help="동의어를 물을 용어 목록 파일 (용어<TAB>분야)"
    )
    args = p.parse_args()
    if not args.abbrev and not args.terms:
        p.error("--abbrev 또는 --terms 중 하나는 있어야 해요")
    oc = law_oc()
    OUT.mkdir(exist_ok=True)
    if args.abbrev:
        abbrev(oc)
    if args.terms:
        synonyms(oc, args.terms)


if __name__ == "__main__":
    main()
