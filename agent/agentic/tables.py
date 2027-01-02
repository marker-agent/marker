"""표 확인: 답의 금액 · 비율이 표의 **맞는 행 · 열 · 표**에서 왔는지, 표 자체의 계산이 맞는지 코드로 봄 (LLM 0번, 12/30 하윤).

왜: 표에는 비슷한 숫자가 많아 옆 행 · 옆 열 · 옆 표(남자 표 ↔ 여자 표) 값을 답해도 "원문에 있는 숫자"라 그냥 지나감.
    그리고 원본 표가 틀렸으면 정답도 봇 답도 같이 틀려서, 채점만으로는 절대 안 보임.

grids(pages)          표마다 {제목 줄(앞 쪽에서 이어받음), 열 이름(합친 칸 풀기), 행 이름, 값, suspect}
check(질문, 답, 표들)  값마다 맞음 · 다름 · 의심(원본 표의 계산이 안 맞음). 어느 칸인지 못 정하면 아무 말도 안 함
audit(표들)           원본 표의 계산이 안 맞는 곳 (비율 열 = B/A, 기간 × 매달 내는 돈)
flag(판정, …)         채점에 붙임: 맞다고 한 답인데 '다름'이거나 정답이 '의심' 표에서 나왔으면 → 확인 필요 (틀림으로 바꾸지 않음)

상품 이름 · 보장 이름은 하나도 안 적음. 비슷한 표끼리 제목을 견줘 서로 다른 낱말(1형 ↔ 2형, 남자 ↔ 여자)을 그때그때 찾음.
원 · %가 붙은 값(또는 소수 셋째 자리까지 있는 값)만 봄: '3년' · '2개' 같은 값은 조건으로도 쓰여 헷갈림.
"""

from __future__ import annotations

import re
from decimal import Decimal
from difflib import SequenceMatcher
from functools import lru_cache

from evidence.table_rows import parse_tables
from judge.numbers import VALUE_RE, extract_values

from agentic.review import BAD

SAME, DIFF, SUSPECT = "맞음", "다름", "의심"
# 같은 말 (한국어 일반, 상품 낱말 아님)
ALIAS = [
    (r"남성|남아|아들", "남자"),
    (r"여성|여아|딸(?!기)", "여자"),
    (r"(?<=\d)\s*살", "세"),
]
_CELL_VALUE = re.compile(r"^[△\-]?[\d,.]+(?:\s*[만천억]*\s*원|\s*%|$)")
_UNIT_NOTE = re.compile(r"단위\s*[-:：]?\s*([만천억]*)\s*(원|%)")
_NUMBERED = re.compile(r"^\s*(\d{1,2})\s*[.)]\s*(?=\D)")
_SENTENCE = re.compile(r"(?:다|요|오)\.?\s*$|^\s*[※*]")
_LIMIT = r"(?!\s*(?:미만|이상|이하|이내|초과|이후|이전|까지|부터))"


def _norm(s: str) -> str:
    s = re.sub(r"(?<=\d),(?=\d{3})", "", s or "")
    for a, b in ALIAS:
        s = re.sub(a, b, s)
    return re.sub(r"[\s*]", "", s)


def _bare(name: str) -> str:
    """열 이름에서 (A) 같은 표시를 뺌."""
    return re.sub(r"[·\s]|\([^)]*\)", "", name)


# ── 표 읽기 ──
def _columns(header: list[str], rows: list[list[str]]) -> list[tuple[str, int]]:
    """합친 칸을 풀며 같은 값이 옆으로 반복된 열을 하나로 → [(이름, 열 번호)]. 이름은 반복된 칸 중 적힌 것."""
    n = max([len(header), *(len(r) for r in rows)])
    at = lambda r, i: r[i] if i < len(r) else ""  # noqa: E731
    out: list[list] = []
    for i in range(n):
        name, data = at(header, i), [at(r, i) for r in rows]
        if out and data == out[-1][2] and (not name or out[-1][0] in ("", name)):
            out[-1][0] = out[-1][0] or name
            continue
        out.append([name, i, data])
    return [(name, i) for name, i, _ in out]


def _grid(doc: str, page: int, context: list[str], t: dict) -> dict | None:
    cols = _columns(t["header"], t["rows"])
    rows = [[r[i] if i < len(r) else "" for _, i in cols] for r in t["rows"]]
    if len(cols) < 2 or not rows:
        return None
    first = len(cols) - 1
    for c in range(1, len(cols)):
        filled = [r[c] for r in rows if r[c]]
        if filled and sum(bool(_CELL_VALUE.match(x)) for x in filled) * 2 > len(filled):
            first = c
            break
    m = _UNIT_NOTE.search(" ".join(context))
    return {
        "doc": doc,
        "page": page,
        "context": context,
        "cols": [name for name, _ in cols],
        "labels": first,  # 앞에서부터 몇 열이 행 이름인가
        "rows": rows,
        "unit": m[2] if m else "",
        "times": extract_values(f"1{m[1]}원")[0].amount if m and m[1] else Decimal(1),
        "suspect": "",
    }


def _inherit(context: list[str], before: dict | None, g: dict) -> list[str]:
    """'2. 여자'로 시작하는 표는 앞 표의 '1. …' 위에 있던 제목(■1형 [기준 …])을 이어받음."""
    if before is None or before["cols"] != g["cols"]:
        return context
    nums = [int(m[1]) if (m := _NUMBERED.match(x)) else 0 for x in context]
    first = next((n for n in nums if n), 0)
    if first < 2:
        return context
    for i, x in enumerate(before["context"]):
        m = _NUMBERED.match(x)
        if m and int(m[1]) == first - 1:
            return before["context"][:i] + context
    return context


@lru_cache(maxsize=8)
def _read(pages: tuple) -> list[dict]:
    out: list[dict] = []
    above: list[str] = []
    doc = None
    for d, page, text in pages:
        if d != doc:
            doc, above = d, []
        lines = text.splitlines()
        i = 0
        while i < len(lines):
            s = lines[i].strip()
            if not s.startswith("|"):
                if s and not s.startswith("[표]"):
                    above = [] if len(s) > 80 or _SENTENCE.search(s) else above + [s]
                i += 1
                continue
            j = i
            while j < len(lines) and lines[j].lstrip().startswith("|"):
                j += 1
            for t in parse_tables("\n".join(lines[i:j]), min_lines=2):
                g = _grid(d, page, above[-6:], t)
                if g is None:
                    continue
                last = out[-1] if out and out[-1]["doc"] == d else None
                g["context"] = _inherit(g["context"], last, g)
                m = _UNIT_NOTE.search(" ".join(g["context"]))
                if m:
                    g["unit"] = m[2]
                    if m[1]:
                        g["times"] = extract_values(f"1{m[1]}원")[0].amount
                out.append(g)
            above, i = [], j
    for g in out:
        g["others"] = _others(g, out)
    for x in audit(out):
        out[x["grid"]]["suspect"] = x["why"]
    return out


def grids(pages: list[dict]) -> list[dict]:
    key = sorted((p.get("doc_id") or "", p["page"], p.get("text") or "") for p in pages)
    return _read(tuple(key))


def _tokens(g: dict) -> list[str]:
    text = "\n".join(_NUMBERED.sub("", x) for x in g["context"])
    text = re.sub(r"(?<=\d),(?=\d{3})", "", text)
    for a, b in ALIAS:
        text = re.sub(a, b, text)
    return re.findall(r"\d[\d.]*[가-힣%]*|[가-힣A-Za-z]+", text)


def _others(g: dict, every: list[dict]) -> list[dict]:
    """모양이 같은 표(열 이름 · 행 이름이 같음)마다 제목에서 갈리는 낱말 짝 → [{page, pairs: [(내 말, 그쪽 말)]}]."""
    mine, names = _tokens(g), [r[: g["labels"]] for r in g["rows"]]
    out = []
    for o in every:
        if o is g or o["doc"] != g["doc"] or o["cols"] != g["cols"]:
            continue
        if [r[: o["labels"]] for r in o["rows"]] != names:
            continue
        theirs, pairs = _tokens(o), []
        for op, a, b, c, d in SequenceMatcher(None, mine, theirs, False).get_opcodes():
            if op != "replace":
                continue
            shape = lambda x: re.sub(r"\d[\d.]*", "#", x)  # noqa: E731
            pairs += [
                (x, y)
                for k, (x, y) in enumerate(zip(mine[a:b], theirs[c:d]))
                if b - a == d - c or shape(x) == shape(y)
            ]
        if pairs:
            out.append({"grid": o, "pairs": pairs})
    return out


# ── 원본 표의 계산 ──
def _num(cell: str) -> Decimal | None:
    m = re.fullmatch(r"([△\-]?)([\d,]+(?:\.\d+)?)\s*(?:원|%)?", cell.strip())
    if not m:
        return None
    n = Decimal(m[2].replace(",", "") or "0")
    return -n if m[1] else n


def _months(label: str) -> int:
    m = re.fullmatch(r"(?:(\d+)년)?(?:(\d+)개월)?", _norm(label))
    return int(m[1] or 0) * 12 + int(m[2] or 0) if m else 0


def _ratio_issue(g: dict) -> str:
    """'환급률 (B/A)'처럼 식이 적힌 열이 실제로 그 값인가 (적힌 자릿수까지)."""
    tag = {
        m[1]: i for i, c in enumerate(g["cols"]) if (m := re.search(r"\(([A-Z])\)", c))
    }
    for i, c in enumerate(g["cols"]):
        m = re.search(r"\(([A-Z])\s*[/÷]\s*([A-Z])\)", c)
        if not m or m[1] not in tag or m[2] not in tag:
            continue
        for r in g["rows"]:
            up, down, said = _num(r[tag[m[1]]]), _num(r[tag[m[2]]]), _num(r[i])
            if None in (up, down, said) or not down:
                continue
            got = up / down * (100 if "%" in r[i] else 1)
            if abs(got - said) > Decimal(1).scaleb(said.as_tuple().exponent):
                return f"{r[0]} 행: {_bare(c)} {r[i]}인데 계산하면 {got:.1f}"
    return ""


def _paid(g: dict, amount: Decimal) -> list[tuple[str, str, Decimal]] | None:
    """'매달 내는 돈 × 기간'인 열이 있으면 어긋난 행들 (없으면 []), 그런 열이 없으면 None."""
    rows = [(r, _months(r[0])) for r in g["rows"]]
    if len(rows) < 3 or not all(n for _, n in rows):
        return None
    for c in range(g["labels"], len(g["cols"])):
        bad = [(r[0], r[c], amount * n) for r, n in rows if _num(r[c]) != amount * n]
        if not bad:
            return []
    return None


def _paid_issue(g: dict) -> str:
    """비슷한 표에선 '매달 × 기간'이 맞는데 이 표만 안 맞음 (옆 표 값을 그대로 옮겨 적은 경우)."""
    whys = []
    for o in g["others"]:
        for mine, theirs in o["pairs"]:
            if not (re.fullmatch(r"\d{3,}", mine) and re.fullmatch(r"\d{3,}", theirs)):
                continue
            if _paid(o["grid"], Decimal(theirs)) != [] or _paid(g, Decimal(mine)) == []:
                continue
            why = f"매달 {int(mine):,}원인데 기간별로 낸 돈이 안 맞음"
            if _paid(g, Decimal(theirs)) == []:
                why += f" (매달 {int(theirs):,}원으로 계산한 값)"
            if o["grid"]["rows"] == g["rows"]:
                why += f". 값이 {o['grid']['page']}쪽 표와 전부 같음"
            whys.append(why)
    return max(whys, key=len, default="")


def audit(gs: list[dict]) -> list[dict]:
    """원본 표의 계산이 안 맞는 곳."""
    out = []
    for i, g in enumerate(gs):
        why = _ratio_issue(g) or _paid_issue(g)
        if why:
            out.append({"grid": i, **_where(g), "why": why})
    return out


# ── 답 확인 ──
def _where(g: dict) -> dict:
    return {"doc": g["doc"], "page": g["page"], "title": " · ".join(g["context"][-4:])}


def _money(m: re.Match) -> bool:
    v = extract_values(m[0])
    return bool(v) and (v[0].unit in ("원", "%") or bool(re.search(r"\.\d{3,}", m[0])))


def _spans(word: str, text: str, echo: str = "") -> list[int]:
    """word가 나온 자리. 숫자는 통째로(15년 속의 5년은 아님), 제목에 늘 있는 말('15년만기')은 뺌."""
    if not word:
        return []
    left = r"(?<!\d)(?<!\d\.)" if word[0].isdigit() else ""
    right = (r"(?!\d)" if word[-1].isdigit() else "") + (
        _LIMIT if word[0].isdigit() else ""
    )
    return [
        m.start()
        for m in re.finditer(left + re.escape(word) + right, text)
        if not (
            len(tail := text[m.start() : m.end() + 2]) > len(word) + 1 and tail in echo
        )
    ]


def _side(mine: str, others: list[str], before: str, after: str, q: str, echo: str):
    """값이 어느 쪽 이야기인가: 1 내 쪽 · -1 다른 쪽 · 0 모름. 답에서 값 앞에 나온 말이 먼저, 없으면 질문."""
    others = [o for o in others if o and o != mine]

    def seen(text):
        me = _spans(mine, text, echo)
        cover = {k for s in me for k in range(s, s + len(mine))}
        them = [s for o in others for s in _spans(o, text, echo) if s not in cover]
        return me, them

    if mine and re.match(r"[(（][^)）]*" + re.escape(mine), after):
        return 1
    for text in (before, q):
        me, them = seen(text)
        if me and them:
            low, high = sorted((max(me), max(them)))
            mixed = not any(_money(m) for m in VALUE_RE.finditer(text[low:high]))
            return 1 if mixed or max(me) > max(them) or text is q else -1
        if me or them:
            return 1 if me else -1
    return 0


def _judge(g: dict, r: list[str], c: int, before: str, seg: str, after, q, alone: bool):
    """이 칸이 질문 · 답이 말하는 칸인가 → (맞은 이유 수, 어긋난 이유들)."""
    good, bad = 0, []
    echo = _norm(" ".join(g["context"]))
    # ① 어느 표
    for o in g["others"]:
        for mine, theirs in o["pairs"]:
            s = _side(mine, [theirs], before, after, q, "")
            good += s > 0
            if s < 0 and theirs not in (x for x, _ in bad):
                bad.append((theirs, f"'{theirs}'를 묻는데 '{mine}' 표의 값"))
    # ② 어느 행
    for k in range(g["labels"]):
        mine = _norm(r[k])
        if not mine or len(mine) > 24:
            continue
        rest = [_norm(x[k]) for x in g["rows"]]
        s = _side(mine, [x for x in rest if len(x) <= 24], before, after, q, echo)
        good += s > 0
        if s < 0:
            bad.append((mine, f"'{r[k]}' 행의 값"))
    # ③ 어느 열 (원은 원끼리, %는 %끼리)
    mine = _norm(_bare(g["cols"][c]))
    rest = [
        _norm(_bare(name))
        for k, name in enumerate(g["cols"])
        if k >= g["labels"] and k != c and ("%" in r[k]) == ("%" in r[c])
    ]
    # 끝 세 글자만 맞아도 같은 열로 봄 (해지환급금 = 해약환급금). 다른 열과 끝이 같으면 이름 전체로
    tail = mine if any(x != mine and x[-3:] == mine[-3:] for x in rest) else mine[-3:]
    near = seg if tail in seg or any(x and x in seg for x in rest) else q
    if (
        near is q and not alone
    ):  # 묻지 않은 값까지 덧붙인 답 ("72만원 중 36만원") → 질문만으론 모름
        near = ""
    if mine and tail in near:
        good += 1
    elif any(x and x != mine and x in near for x in rest):
        bad.append((mine, f"'{_bare(g['cols'][c])}' 열의 값"))
    return good, [why for _, why in bad]


def _cell_values(g: dict, r: list[str], c: int):
    """칸의 값들 → [(수, 단위)]. 숫자만 적힌 칸은 제목의 '단위: 원'을 따름."""
    if (n := _num(r[c])) is not None and not re.search(r"원|%", r[c]):
        return [(n * g["times"], g["unit"])]
    return [(v.amount, v.unit) for v in extract_values(r[c]) if v.unit in ("원", "%")]


def check(question: str, answer: str, gs: list[dict], derived: bool = False) -> dict:
    """→ {result: 맞음 · 다름 · 의심 · '', values: [{value, result, why, 칸}]}. derived: 계산한 답이라 표에 없는 값이 정상."""
    q, text = _norm(question), _norm(answer)
    found = [m for m in VALUE_RE.finditer(text) if _money(m)]
    amounts = [extract_values(m[0])[0] for m in found]
    out = []
    end = 0
    for m, v in zip(found, amounts):
        before, seg, after = text[: m.start()], text[end : m.start()], text[m.end() :]
        end = m.end()
        if after.startswith("→"):  # '앞 값 → 바뀐 값'의 앞 값
            continue
        alone = sum(a.unit == v.unit for a in amounts) == 1
        part = (
            bool(re.match(r"[×xX*÷/+]", after)) or before[-1:] in "×÷"
        )  # 계산식 안의 수
        hits, target = [], {}
        for g in gs:
            for r in g["rows"]:
                for c in range(g["labels"], len(g["cols"])):
                    same = [
                        (n, u)
                        for n, u in _cell_values(g, r, c)
                        if (u == v.unit or not (u and v.unit))
                    ]
                    if not same:
                        continue
                    good, bad = _judge(g, r, c, before, seg, after, q, alone)
                    if any(n == v.amount for n, _ in same):
                        hits.append((len(bad), -good, g, r, c, bad))
                    elif (
                        len(same) == 1 and not bad and _norm(_bare(g["cols"][c])) in seg
                    ):
                        target.setdefault((good, same[0][0]), (g, r, c))
        said = re.sub(r"\d{4,}", lambda x: f"{int(x[0]):,}", m[0])
        row = {"value": said, "result": "", "why": ""}
        hits = [h for h in hits if h[1] < 0]  # 질문 · 답과 이어지는 말이 있는 칸만
        if hits:
            hits.sort(key=lambda h: (h[0], bool(h[2]["suspect"]), h[1]))
            n, _, g, r, c, bad = hits[0]
            row["result"] = DIFF if n else SUSPECT if g["suspect"] else SAME
            row["why"] = " · ".join(bad) or g["suspect"]
        elif target and not derived and not part and v.amount not in _made(amounts, v):
            top = max(k[0] for k in target)
            best = [(k[1], w) for k, w in target.items() if k[0] == top]
            if top < 3 or len(best) > 1:  # 표 · 행 · 열이 다 정해질 때만
                continue
            n, (g, r, c) = best[0]
            if n and abs(v.amount - n) / abs(n) < Decimal("0.01"):
                continue  # 어림해서 말함
            row["result"], row["why"] = DIFF, f"표에는 {r[c]}"
            if n and v.amount and _slip(v.amount / n):
                row["why"] += " (자릿수가 다름)"
        else:
            continue
        row.update(_where(g), row=" · ".join(x for x in r[: g["labels"]] if x))
        out.append({**row, "col": _bare(g["cols"][c])})
    kinds = {x["result"] for x in out}
    return {
        "result": next((k for k in (DIFF, SUSPECT, SAME) if k in kinds), ""),
        "values": out,
    }


def _slip(x: Decimal) -> bool:
    return abs(x).normalize().as_tuple().digits == (1,)


def _made(amounts: list, v) -> set[Decimal]:
    """답의 다른 값끼리 더하거나 뺀 값 (두 표의 차액 등)."""
    xs = [a.amount for a in amounts if a is not v and a.unit == v.unit]
    return {f for a in xs for b in xs for f in (a + b, a - b, b - a)}


def issue(q: dict, pages: list[dict]) -> str:
    """출제 검사: 정답의 값이 표의 다른 칸이거나 원본 표가 이상하면 그 이유."""
    got = check(
        q.get("question") or "",
        q.get("answer") or "",
        grids(pages),
        derived=q.get("type") == "계산",
    )
    bad = [x for x in got["values"] if x["result"] in (DIFF, SUSPECT)]
    if not bad:
        return ""
    x = bad[0]
    head = (
        "정답이 표와 다름"
        if x["result"] == DIFF
        else "원본 표의 계산이 안 맞아 정답을 못 믿음"
    )
    return (
        f"표 확인: {head} ({x['value']} · {x['page'] % 10000}쪽 {x['row']}: {x['why']})"
    )


def flag(
    v: dict, question: str, answer: str, intended: str, pages, review: str
) -> dict:
    """판정에 표 확인을 붙임. 맞다고 했는데 표와 다르거나, 원본 표가 의심스러우면 결론만 '확인 필요'로."""
    gs = grids(pages)
    got = check(question, answer, gs)
    key = check(question, intended, gs) if intended else {"result": "", "values": []}
    if not got["values"] and not key["values"]:
        return v
    v = {**v, "tableCheck": {"answer": got, "intended": key}}
    wrong = v.get("verdict") in BAD
    suspect = SUSPECT in (got["result"], key["result"])
    if key["result"] == DIFF or suspect or (got["result"] == DIFF and not wrong):
        v.update(decision=review, tableConflict=True)
        if wrong:  # 정답을 못 믿으니 틀림으로 세지 않음 (독립 판정은 남김)
            v["independent"] = {"verdict": v["verdict"], "cause": v.get("cause", "")}
            v.update(verdict="unknown_ok", cause="")
        v["tableReasons"] = reasons(v)
    return v


def reasons(v: dict) -> list[str]:
    """사람에게 보여 줄 이유 (review.review_reasons가 이어 붙임)."""
    out = []
    for who, name in (("answer", "봇 답"), ("intended", "정답")):
        for x in v["tableCheck"][who]["values"]:
            if x["result"] in (DIFF, SUSPECT):
                kind = "표와 다름" if x["result"] == DIFF else "원본 표가 이상함"
                out.append(f"{name} {x['value']}: {kind} ({x['page']}쪽 {x['why']})")
    return list(dict.fromkeys(out))
