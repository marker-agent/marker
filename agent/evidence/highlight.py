"""PDF에서 "딱 그 숫자"의 자리 찾기: 정답 숫자를 근거 문장 안에서만 찾아 칠할 네모를 돌려준다 (LLM 없음).

왜: 같은 숫자가 한 쪽에 여러 번 나온다. 숫자로 찾으면 엉뚱한 "30일"까지 칠한다.
그래서 근거 문장의 자리를 먼저 찾고, 그 안의 정답 숫자만 고른다.

쓰는 법
    highlight("약관.pdf", [{"page": 3, "quote": "… 30일 이내에 …"}], gold="30일 이내", question="며칠 안에?")
    → [{"page": 3, "text": "30일", "rects": [[0.41, 0.22, 0.45, 0.24]]}]

확실하지 않으면 빈 목록이다. 화면은 그때 칠하지 않고 근거 쪽만 연다.
- 근거 문장이 그 쪽에 없거나 두 곳 이상일 때
- 정답 숫자 가운데 하나라도 근거에서 못 찾았을 때
- 정답 숫자는 하나인데 한 근거 안에 같은 숫자가 두 번 이상 나올 때 (뜻이 다를 수 있음)
- 정답에 숫자가 없을 때, 글자 층이 없는 스캔 쪽일 때, PyMuPDF가 없을 때(pypdf는 글자 자리를 모름)

rects는 쪽 크기를 1로 본 [왼쪽, 위, 오른쪽, 아래]라, 화면 배율이 바뀌어도 그대로 쓴다.
"""

from __future__ import annotations

import math
import re
from collections import Counter
from pathlib import Path

from judge.numbers import VALUE_RE, Value, extract_values, same_value
from judge.rule import clean_gold

_DATE_RE = re.compile(r"(\d{1,2})월\s*(\d{1,2})일")
_DOT_DATE_RE = re.compile(r"\d{2,4}\.\s?\d{1,2}\.\s?\d{1,2}\.?(?!\d)")
# numbers.py가 모르는 단위. "20m"에서 "20"만, "1시간"에서 "1시"만 칠하지 않게
_MORE_UNIT_RE = re.compile(
    r"\s?(kWh|km|cm|mm|kg|mg|mL|ml|dB|㎡|㎥|m|g|L|미터|데시벨|대|살|주|박)(?![A-Za-z])"
)
_UNIT_ALIAS = {"미터": "m", "데시벨": "dB", "ml": "mL", "살": "세"}


def _values(text: str) -> list[tuple[int, int, object]]:
    """글 속의 값 [(시작, 끝, 값)]. 날짜(7월 1일)는 한 덩어리로 본다."""
    out: list[tuple[int, int, object]] = []

    def blank(m: re.Match) -> str:
        return " " * len(m.group())

    text = _DOT_DATE_RE.sub(blank, text)
    for m in _DATE_RE.finditer(text):
        out.append((m.start(), m.end(), (int(m[1]), int(m[2]))))
    text = _DATE_RE.sub(blank, text)
    for m in VALUE_RE.finditer(text):
        found = extract_values(m.group())
        if len(found) != 1:
            continue
        v, end = found[0], m.end()
        if v.unit == "시" and text[end : end + 1] == "간":  # 9시 ≠ 9시간
            v, end = Value(v.amount, "시간"), end + 1
        elif not v.unit and (u := _MORE_UNIT_RE.match(text, end)):
            v, end = Value(v.amount, _UNIT_ALIAS.get(u[1], u[1])), u.end()
        out.append((m.start(), end, v))
    return sorted(out, key=lambda x: x[:2])


def _same(a: object, b: object) -> bool:
    if isinstance(a, Value) and isinstance(b, Value):
        return same_value(a, b)
    return a == b


def _wanted(gold: str, question: str) -> list[object]:
    """칠할 값: 정답의 값에서 질문에 이미 나온 값을 뺀 것. 다 빠지면(예: "5년 맞죠?" → "네, 5년") 정답의 값 그대로."""
    gold_values: list[object] = []
    for _, _, v in _values(clean_gold(gold)):
        if not any(_same(v, o) for o in gold_values):
            gold_values.append(v)
    asked = [v for _, _, v in _values(question)]
    new = [v for v in gold_values if not any(_same(v, a) for a in asked)]
    return new or gold_values


def _rows(quote: str) -> list[str]:
    """표 근거(tables.py의 마크다운 표)는 한 줄씩 따로 찾는다. 합친 칸이라 옆으로 되풀이된 글은 하나로."""
    if "|" not in quote:
        return [quote]
    out = []
    for line in quote.splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if all(re.fullmatch(r":?-{2,}:?|", c) for c in cells):
            continue
        out.append(
            " ".join(
                c for i, c in enumerate(cells) if c and (i == 0 or c != cells[i - 1])
            )
        )
    return out


def locate(text: str, quote: str) -> tuple[int, int] | None:
    """쪽 글에서 근거 문장의 (시작, 끝). 띄어쓰기 · 줄바꿈은 무시. 없거나 두 곳 이상이면 None."""
    idx = [i for i, c in enumerate(text) if not c.isspace()]
    flat = "".join(text[i] for i in idx)
    q = re.sub(r"\s", "", quote)
    first = flat.find(q) if len(q) >= 2 else -1
    if first < 0 or flat.find(q, first + 1) >= 0:
        return None
    return idx[first], idx[first + len(q) - 1] + 1


def _closest(hits: list[tuple[int, int, int]]) -> list[tuple[int, int, int]]:
    """값이 여러 개면 서로 가장 가까이 모인 한 묶음만 ("12개월 이상 10kWh" 옆 줄의 다른 "12개월"은 뺌).
    값이 하나인데 여러 번 나오면 어느 것인지 알 수 없어 버린다 ("1년 부담보"와 "1년 감액"이 한 줄에 있는 약관 표)."""
    keys = {k for _, _, k in hits}
    if len(keys) < 2:
        return hits if len(hits) == 1 else []
    best = hits
    for i in range(len(hits)):
        for j in range(i, len(hits)):
            if {k for _, _, k in hits[i : j + 1]} == keys:
                if hits[j][1] - hits[i][0] < best[-1][1] - best[0][0]:
                    best = hits[i : j + 1]
                break
    return best


def find_values(
    pages: dict[int, str], evidence: list[dict], gold: str, question: str = ""
) -> list[tuple[int, int, int]]:
    """칠할 자리 [(쪽, 시작, 끝)]. pages는 {쪽: 글}, evidence는 [{"page", "quote"}]. 확실하지 않으면 빈 목록."""
    wanted = _wanted(gold, question)
    spots: set[tuple[int, int, int]] = set()
    seen: set[int] = set()
    for ev in evidence:
        text = pages.get(ev["page"], "")
        for row in _rows(ev["quote"]):
            at = locate(text, row)
            if at is None:
                continue
            part = text[at[0] : at[1]].replace("\n", " ")
            hits = [
                (at[0] + s, at[0] + e, k)
                for s, e, v in _values(part)
                for k, w in enumerate(wanted)
                if _same(v, w)
            ]
            for s, e, k in _closest(hits):
                spots.add((ev["page"], s, e))
                seen.add(k)
    return sorted(spots) if wanted and len(seen) == len(wanted) else []


def _grams(text: str) -> set[str]:
    """낱말을 두 글자씩 자른 조각. 조사 · 어미가 달라도("신고는" · "신고를") 겹치게. 숫자는 통째로도 넣는다."""
    out: set[str] = set()
    for word in re.findall(r"[가-힣A-Za-z0-9.,%]+", text):
        word = word.strip(".,").replace(",", "")
        if word[:1].isdigit():
            out.add(word)
        out |= {word[i : i + 2] for i in range(len(word) - 1)}
    return out


def closest_lines(text: str, gold: str, question: str = "") -> tuple[int, int] | None:
    """근거 문장이 기록에 없을 때: 쪽 글에서 정답과 가장 겹치는 줄 묶음(최대 5줄)의 (시작, 끝).

    흔한 말보다 그 쪽에 드문 말이 겹칠 때 점수가 높다. 정답에 값(30일 · 75%)이 있으면 그 값이 든 줄만 본다.
    자신이 없으면 None."""
    lines, at = [], 0
    for line in text.split("\n"):
        lines.append((at, at + len(line), _grams(line)))
        at += len(line) + 1
    count = Counter(g for *_, gs in lines for g in gs)
    want, asked = _grams(clean_gold(gold)), _grams(question)
    values = _wanted(gold, question)

    def size(gs: set[str]) -> float:
        return sum(math.log(1 + len(lines) / count[g]) for g in gs if count[g])

    if not want or len(want & set(count)) < 0.3 * len(want):
        return None  # 정답의 말이 이 쪽에 거의 없다
    all_want, all_asked = size(want), size(asked) or 1
    best, pick = 0.0, None
    for i in range(len(lines)):
        got: set[str] = set()
        for j in range(i, min(len(lines), i + 5)):
            got = got | lines[j][2]
            if not lines[i][2] or not lines[j][2]:
                continue
            score = (
                size(want & got) / all_want
                + 0.3 * size(asked & got) / all_asked
                + 0.6 * size(got & (want | asked)) / size(got)
            )
            # 값까지 맞춰 보는 정답은 글이 조금 덜 겹쳐도 믿는다
            if score <= max(best, 0.85 if values else 1.05):
                continue
            part = text[lines[i][0] : lines[j][1]].replace("\n", " ")
            here = [v for _, _, v in _values(part)]
            if values and not any(_same(v, w) for v in here for w in values):
                continue
            best, pick = score, (i, j)
    if pick is None:
        return None
    i, j = pick

    def adds(k: int) -> bool:  # 이 줄을 빼면 정답의 값이나 말이 줄어드나
        line = text[lines[k][0] : lines[k][1]]
        if any(_same(v, w) for _, _, v in _values(line) for w in values):
            return True
        rest = set().union(*(lines[x][2] for x in range(i, j + 1) if x != k))
        return size((want & lines[k][2]) - rest) > 0.06 * all_want

    while i < j and not adds(j):
        j -= 1
    while i < j and not adds(i):
        i += 1
    return lines[i][0], lines[j][1]


def _page_chars(page) -> list[tuple[str, tuple | None]]:
    """쪽의 글자마다 (글자, 네모). 줄 끝에는 ("\\n", None). 네모 높이는 글자 크기로 잡는다(글꼴이 준 높이는 너무 큼)."""
    import pymupdf

    w, h = page.rect.width, page.rect.height
    out: list[tuple[str, tuple | None]] = []
    for block in page.get_text("rawdict")["blocks"]:
        for line in block.get("lines", []):
            flat = abs(line["dir"][1]) < 0.01  # 가로로 쓴 줄
            for span in line["spans"]:
                for c in span["chars"]:
                    r = pymupdf.Rect(c["bbox"])
                    if flat:
                        r.y0 = c["origin"][1] - span["size"] * 0.88
                        r.y1 = c["origin"][1] + span["size"] * 0.2
                    r = r * page.rotation_matrix
                    out.append((c["c"], (r.x0 / w, r.y0 / h, r.x1 / w, r.y1 / h)))
            out.append(("\n", None))
    return out


def _merge(boxes: list[tuple]) -> list[list[float]]:
    """이어진 글자는 네모 하나로. 줄이 바뀌면 새 네모."""
    out: list[list[float]] = []
    for b in boxes:
        if out and abs(out[-1][1] - b[1]) < 0.003 and -0.005 < b[0] - out[-1][2] < 0.02:
            out[-1] = [out[-1][0], min(out[-1][1], b[1]), b[2], max(out[-1][3], b[3])]
        else:
            out.append(list(b))
    return [[round(x, 4) for x in r] for r in out]


def highlight_page(
    pdf: str | Path, page: int, gold: str, question: str = ""
) -> dict[str, list]:
    """근거 문장 없이 쪽 번호만 아는 기록용: {"lines": 정답과 맞는 줄의 네모, "marks": highlight()와 같은 모양의 값}."""
    empty: dict[str, list] = {"lines": [], "marks": []}
    try:
        import pymupdf
    except ImportError:
        return empty
    with pymupdf.open(pdf) as doc:
        if not 1 <= page <= len(doc):
            return empty
        chars = _page_chars(doc[page - 1])
    text = "".join(c for c, _ in chars)

    def find(quote: str) -> list[tuple[int, int]]:
        found = find_values(
            {page: text}, [{"page": page, "quote": quote}], gold, question
        )
        # 단위 없는 숫자("1개"의 1)는 목록 번호 "1."까지 걸려서 뺀다
        return [(s, e) for _, s, e in found if not text[s:e].strip().isdigit()]

    def rects(s: int, e: int) -> list[list[float]]:
        return _merge([b for c, b in chars[s:e] if b and not c.isspace()])

    at = closest_lines(text, gold, question)
    spots = (find(text[at[0] : at[1]]) if at else []) or find(text)
    if at and spots and not any(at[0] <= s < at[1] for s, _ in spots):
        at = None  # 둘이 다른 곳을 가리키면 값 쪽을 믿는다
    return {
        "lines": rects(*at) if at else [],
        "marks": [
            {
                "page": page,
                "text": re.sub(r"\s+", " ", text[s:e]),
                "rects": rects(s, e),
            }
            for s, e in spots
        ],
    }


def highlight(
    pdf: str | Path, evidence: list[dict], gold: str, question: str = ""
) -> list[dict]:
    """PDF에서 칠할 네모 [{"page", "text", "rects"}]. 쪽은 1부터. 확실하지 않으면 빈 목록 (맨 위 설명)."""
    try:
        import pymupdf
    except ImportError:
        return []
    with pymupdf.open(pdf) as doc:
        chars = {
            n: _page_chars(doc[n - 1])
            for n in {ev["page"] for ev in evidence}
            if 1 <= n <= len(doc)
        }
    texts = {n: "".join(c for c, _ in cs) for n, cs in chars.items()}
    out = []
    for n, s, e in find_values(texts, evidence, gold, question):
        boxes = [box for c, box in chars[n][s:e] if box and not c.isspace()]
        text = re.sub(r"\s+", " ", texts[n][s:e])
        out.append({"page": n, "text": text, "rects": _merge(boxes)})
    return out
