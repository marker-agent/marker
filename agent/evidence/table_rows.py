"""표 행 질의: 쪽 글의 마크다운 표(PyMuPDF 표 구조화 #185 결과)를 행 · 열로 쪼개, 값이 어느 행 · 열에서 왔는지 찾는다 (12/21).

왜: 공공 W1-38 v02 "100원 이상 300원 이하" — 근거 표(PUB-D05 p11)가 채점 근거에 있었는데도 채점기가
'원문에 없음'으로 분류했다. 그 값은 표의 '1,000㎖ 이상' 행 · '2016년 12월 31일 이전' 열 값이었다.
표 값은 행 조건 · 열 조건이 붙어야 맞는 값이라, 값만 보면 판정이 흔들린다.

하는 일 (LLM 0번)
  parse_tables(text)            → [{title, header, rows: [[칸...]]}]  (목차처럼 '. . .'가 많은 덩이는 표로 안 봄)
  locate(values, pages)         → 값마다 그 값이 든 칸들 {chunkId, title, row(행 이름), column(열 제목), cell}
  check_claim(claim, question, pages)
      주장의 값(단위 있는 숫자만)마다, 그 값이 든 칸들 중 질문 · 주장과 가장 맞는 칸 하나를 고른 뒤
        - other_row: 같은 표에서 질문이 그 칸의 행보다 다른 행을 분명히 더 가리킴
        - condition_unstated: 같은 열에 다른 값이 있는데(행에 따라 값이 갈림) 그 칸의 행 조건이 질문 · 주장에 없음
채점 판정은 바꾸지 않는다: 플래그만 낸다. 판정에 넣는 건 차등 비교 뒤 (채점 기준 변경).
"""

from __future__ import annotations

import re

from judge.numbers import extract_values, same_value

from evidence.index import char2

_SEP = re.compile(r"^\|\s*:?-{3,}")
_TOC = re.compile(r"(?:\.\s){4,}")
_COND = re.compile(r"이상|미만|초과|이하|까지|부터")
ROW_SAID, OTHER_GAP, TABLE_REL = 0.5, 0.1, 0.15


def _cells(line: str) -> list[str]:
    return [c.strip() for c in line.strip().strip("|").split("|")]


def parse_tables(text: str, min_lines: int = 3) -> list[dict]:
    """'| a | b |' 줄이 이어진 덩이 = 표 하나. 바로 앞 '[표] 제목' 줄이 있으면 title."""
    out, lines = [], (text or "").splitlines()
    i = 0
    while i < len(lines):
        if not lines[i].lstrip().startswith("|"):
            i += 1
            continue
        j = i
        while j < len(lines) and lines[j].lstrip().startswith("|"):
            j += 1
        block = [ln for ln in lines[i:j] if not _SEP.match(ln.strip())]
        title = (
            lines[i - 1].strip()[3:].strip()
            if i > 0 and lines[i - 1].strip().startswith("[표]")
            else ""
        )
        if len(block) >= min_lines and not _TOC.search(" ".join(block)):
            out.append(
                {
                    "title": title,
                    "header": _cells(block[0]),
                    "rows": [_cells(b) for b in block[1:]],
                }
            )
        i = j
    return out


def _vals(text: str):
    """단위가 있는 값만 (단위 없는 숫자 · 날짜 조각은 엉뚱한 칸에 걸려서 뺌). "1회용"처럼 낱말의 일부인 값도 뺌."""
    return [
        v
        for v in extract_values(text)
        if v.unit
        and v.unit not in ("월", "일", "시")
        and not re.search(re.escape(v.text) + r"용", text)
    ]


def _row_label(row: list[str]) -> list[str]:
    """행 이름 = 앞쪽 칸 중 값이 없는 칸 + 조건처럼 보이는 값 칸(이상 · 미만 …, 금액 · 비율 제외)."""
    lab = row[:1]  # 첫 칸은 늘 행 이름 ("1회용 컵"의 '1회'를 값으로 읽지 않게)
    for c in row[1:]:
        if not _vals(c) or (
            _COND.search(c) and not re.search(r"원|%", c) and len(lab) < 3
        ):
            lab.append(c)
            continue
        break
    return [x for x in lab if x and x != "-"]


def _ov(a: str, b: str) -> float:
    s = set(char2(a))
    return len(s & set(char2(b))) / max(len(s), 1)


def _nums(text: str):
    """값(단위 없어도). ㎖ 같은 기호 단위는 numbers.py가 단위로 못 읽어 숫자만 남으므로 금액으로만 비교."""
    return extract_values(text)


def _vhit(a, b) -> float:
    """a의 값 중 b에 같은 수가 있는 비율 (a에 값이 없으면 None)."""
    if not a:
        return None
    return sum(any(x.amount == y.amount for y in b) for x in a) / len(a)


def _match(label: str, text: str) -> float:
    """행 이름이 글에 나오는 정도: 숫자를 뺀 글자 겹침 + 값이 서로 맞는 정도(양쪽 방향 평균).
    (숫자를 글자로 비교하면 '100원'의 '10' · '00'이 '1,000㎖'와 겹쳐 버림)"""
    strip = lambda x: re.sub(r"[0-9.,]", "", x)  # noqa: E731
    w = _ov(strip(label), strip(text)) if strip(label).strip() else 0.0
    lv, tv = _nums(label), _nums(text)
    if not lv:
        return w
    both = [x for x in (_vhit(lv, tv), _vhit(tv, lv)) if x is not None]
    return 0.5 * w + 0.5 * sum(both) / len(both)


def locate(values, pages: list[dict]) -> list[dict]:
    """값(Value 또는 글)마다 그 값이 든 표 칸들."""
    vals = [v for x in values for v in (_vals(x) if isinstance(x, str) else [x])]
    hits = []
    for p in pages:
        for t in parse_tables(p.get("text", "")):
            for ri, r in enumerate(t["rows"]):
                lab = _row_label(r)
                for ci, cell in enumerate(r):
                    if cell in lab:
                        continue
                    for v in vals:
                        if any(
                            same_value(v, c) and v.unit == c.unit for c in _vals(cell)
                        ):
                            hits.append(
                                {
                                    "chunkId": p.get("chunk_id", ""),
                                    "title": t["title"],
                                    "row": lab,
                                    "column": t["header"][ci]
                                    if ci < len(t["header"])
                                    else "",
                                    "cell": cell,
                                    "value": v.text,
                                    "_t": t,
                                    "_ri": ri,
                                    "_ci": ci,
                                }
                            )
    return hits


def check_claim(claim: str, question: str, pages: list[dict]) -> dict:
    """→ {cells: [...], flags: [...], notes: [...]}. 주장에 단위 있는 값이 없거나 표 칸이 아니면 빈 결과."""
    said = f"{question} {claim}"
    flags, notes, cells = [], [], []
    by_val: dict[str, list[dict]] = {}
    for h in locate([claim], pages):
        by_val.setdefault(h["value"], []).append(h)
    for val, hs in by_val.items():
        # 같은 값이 여러 칸에 있으면 질문 · 주장과 가장 맞는 칸 하나 (예: 300원 = 1회용 컵 행 vs 빈용기 행)
        h = max(
            hs,
            key=lambda x: (_match(" ".join(x["row"]), said), _match(x["column"], said)),
        )
        cells.append({k: v for k, v in h.items() if not k.startswith("_")})
        t, mine = h["_t"], " ".join(h["row"])
        # 질문과 상관없는 표면 건너뜀 (흔한 값 '1년' 같은 게 엉뚱한 표에 걸림)
        if (
            _ov(question, t["title"] + " " + " ".join(" ".join(r) for r in t["rows"]))
            < TABLE_REL
        ):
            cells.pop()
            continue
        labels = [" ".join(_row_label(r)) for r in t["rows"]]
        score = {lab: _match(lab, question) for lab in labels if lab}
        best = max(score, key=score.get) if score else ""
        if (
            best
            and mine
            and best != mine
            and score[best] >= score.get(mine, 0) + OTHER_GAP
        ):
            flags.append("other_row")
            notes.append(
                f"'{val}'은 '{mine}' 행 값인데 질문은 '{best}' 행에 더 가까움 ({t['title']})"
            )
        col = [
            r[h["_ci"]] for r in t["rows"] if h["_ci"] < len(r) and _vals(r[h["_ci"]])
        ]
        varies = len({c for c in col}) > 1
        if varies and mine and _match(mine, said) < ROW_SAID:
            flags.append("condition_unstated")
            notes.append(
                f"'{val}'은 '{mine}' 행 값인데 그 조건이 질문 · 답에 없음 ({t['title']})"
            )
    return {"cells": cells, "flags": sorted(set(flags)), "notes": notes}
