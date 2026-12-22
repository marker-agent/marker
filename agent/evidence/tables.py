"""PDF 표를 '행 · 열 제목이 붙은 마크다운 표'로 바꾸기 (PyMuPDF 전용).

왜 (12/15 김하윤 실험, data/m3/table2/RESULT.md)
  pypdf · PyMuPDF의 그냥 글 뽑기는 표를 줄글로 풀어 버려요. 그러면 "45 이하"가 야간 값인지 주간 값인지가
  열 제목과 떨어져요. 어려운 표 질문 30개 × 3회(500자 조각 검색)에서
  PyMuPDF 표 밖 글 + 이 모듈의 표 83/90 > pypdf 글 77 > pdfplumber 표 74 > docling 50 이었어요.

하는 일
  1. 합친 칸 채우기: PyMuPDF는 합친 칸의 글을 왼쪽 위 칸에만 넣고 덮인 칸은 None으로 주면서,
     칸마다 실제 범위(bbox)를 같이 줘요. 덮인 칸의 가운데 점을 포함하는 합친 칸의 글을 채워요.
     → 세로로 합친 칸(예: 5줄에 걸친 '적용시기')과 가로로 합친 칸(예: '야간 · 심야' 같은 값) 모두 해결
     (왼쪽 행 제목만 위에서 채우는 방식은 오른쪽의 세로 합친 칸을 못 채워서 표가 글보다 못했음)
  2. 여러 줄 열 제목 합치기: "배출허용기준(ppm)" 아래 "공업지역" → "배출허용기준(ppm) · 공업지역"
  3. 표 제목: 표 안 맨 위 '칸 하나만 찬 줄', 없으면 표 바로 위 글 1~2줄
  4. 점선 표처럼 줄을 못 나눠 숫자가 한 칸에 몰린 덩어리는 칸마다 복사하지 않음
"""

from __future__ import annotations

import re

TITLE_GAP = 60  # 표 위 이만큼(pt) 안의 글 줄을 제목 후보로
TITLE_OVERLAP = (
    25  # 표 칸 선이 제목 줄과 살짝 겹치는 경우가 있어 표 위쪽 경계 아래로도 이만큼 봄
)
TITLE_MAX = 150


def clean(c) -> str:
    return " ".join(str(c).split()) if c is not None else ""


def _is_blob(txt: str) -> bool:
    """줄을 못 나눈 숫자 덩어리 (점선 표 등): 길고 숫자가 많음."""
    return len(txt) > 40 and len(re.findall(r"\d+", txt)) >= 5


def fill_table(t) -> dict:
    """PyMuPDF 표 하나(page.find_tables()의 원소) → {title, header, rows}. 칸은 모두 글(빈칸은 "")."""
    grid = [[clean(c) if c is not None else None for c in r] for r in t.extract()]
    rows = list(t.rows)
    if not grid:
        return {"title": "", "header": [], "rows": []}
    owner = {}
    for r, row in enumerate(rows):
        for c, b in enumerate(row.cells):
            if b is not None and c < len(grid[r]):
                owner[tuple(b)] = grid[r][c] or ""
    ncol = max(len(g) for g in grid)
    # 열마다 가운데 x: 그 열에서 시작하는 칸의 왼쪽 끝 ~ 다음 열 칸의 왼쪽 끝
    cx = []
    for c in range(ncol):
        xs = [
            row.cells[c]
            for row in rows
            if c < len(row.cells) and row.cells[c] is not None
        ]
        nxt = [
            row.cells[c + 1][0]
            for row in rows
            if c + 1 < len(row.cells) and row.cells[c + 1] is not None
        ]
        if not xs:
            cx.append(None)
            continue
        x0 = min(b[0] for b in xs)
        x1 = min(nxt) if nxt else max(b[2] for b in xs)
        cx.append((x0 + x1) / 2)
    for r, row in enumerate(rows):
        y = (row.bbox[1] + row.bbox[3]) / 2
        grid[r] += [None] * (ncol - len(grid[r]))
        for c in range(ncol):
            if grid[r][c] is not None or cx[c] is None:
                continue
            for b, txt in owner.items():
                if b[0] - 1 <= cx[c] <= b[2] + 1 and b[1] - 1 <= y <= b[3] + 1:
                    if not _is_blob(txt):
                        grid[r][c] = txt
                    break
    grid = [[c or "" for c in g] for g in grid]

    # 맨 위 '칸 하나만 찬 줄'(합친 칸 채우기 뒤에는 모든 칸이 같은 글)은 표 제목
    title = []
    while len(grid) > 1 and len({c for c in grid[0] if c}) <= 1:
        if any(grid[0]):
            title.append(next(c for c in grid[0] if c))
        grid, rows = grid[1:], rows[1:]

    # 열 제목 줄 수 = 첫 줄 칸 중 가장 여러 줄에 걸친 칸이 덮는 줄 수
    k = 1
    for b in rows[0].cells:
        if b is not None:
            k = max(
                k,
                sum(
                    1
                    for row in rows
                    if b[1] - 1 <= (row.bbox[1] + row.bbox[3]) / 2 <= b[3] + 1
                ),
            )
    k = min(k, len(grid) - 1) if len(grid) > 1 else 1
    header = []
    for c in range(len(grid[0])):
        parts = []
        for r in range(k):
            v = grid[r][c]
            if v and v not in parts:
                parts.append(v)
        header.append(" · ".join(parts))
    return {"title": " ".join(title)[:TITLE_MAX], "header": header, "rows": grid[k:]}


def title_above(lines: list[tuple[float, str]], top: float) -> str:
    """표 바로 위 글 1~2줄. lines = [(줄 아래 y, 글)]"""
    near = [
        t
        for b, t in sorted(lines)
        if top - TITLE_GAP <= b <= top + TITLE_OVERLAP and t.strip()
    ]
    return " ".join(near[-2:])[:TITLE_MAX]


def to_markdown(t: dict) -> str:
    def row(cells):
        return "| " + " | ".join(c.replace("|", "/") for c in cells) + " |"

    h = t["header"]
    out = [f"[표] {t['title']}".rstrip(), row(h), "|" + " --- |" * len(h)]
    out += [row(r) for r in t["rows"]]
    return "\n".join(out)


def _inside(b, r, ratio: float = 0.5) -> bool:
    """글 덩어리 b가 표 영역 r 안에 (면적 ratio 이상) 들어 있나."""
    x0, y0, x1, y1 = max(b[0], r[0]), max(b[1], r[1]), min(b[2], r[2]), min(b[3], r[3])
    if x1 <= x0 or y1 <= y0:
        return False
    return (x1 - x0) * (y1 - y0) >= ratio * max((b[2] - b[0]) * (b[3] - b[1]), 1e-6)


def page_text(pg) -> tuple[str, int]:
    """PyMuPDF 쪽 하나 → (글, 표 개수). 표가 없으면 pg.get_text()와 똑같은 글.
    표가 있으면 표 영역의 글을 빼고, 그 자리(위에서 아래 순서)에 마크다운 표를 넣음."""
    try:
        tabs = pg.find_tables().tables
    except Exception:  # 표 찾기가 실패해도 글은 읽어야 함
        tabs = []
    if not tabs:
        return pg.get_text(), 0
    boxes = [tuple(t.bbox) for t in tabs]
    blocks = [
        b for b in pg.get_text("blocks") if not any(_inside(b[:4], x) for x in boxes)
    ]
    lines = [(b[3], clean(b[4])) for b in blocks]
    tables = []
    for t, box in zip(tabs, boxes):
        f = fill_table(t)
        f["title"] = f["title"] or title_above(lines, box[1])
        tables.append((box[1], to_markdown(f)))
    out, pending = [], sorted(tables)
    for b in blocks:
        while pending and pending[0][0] <= b[1]:
            out.append(pending.pop(0)[1] + "\n")
        out.append(b[4] if b[4].endswith("\n") else b[4] + "\n")
    out += [md + "\n" for _, md in pending]
    return "".join(out), len(tabs)
