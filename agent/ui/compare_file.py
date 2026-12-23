"""비교 화면을 compare.html 파일 하나로 만든다 (#299). MARKER도 인터넷도 없이 브라우저로 열린다.

짝짓기는 화면(app.html cmpJoin)이 한 것을 그대로 받아서, 화면에서 본 것과 파일이 달라지지 않게 한다.
글은 모두 남이 쓴 것(질문 · 봇 답)이라 넣기 전에 escape한다. 모양은 report.html의 CSS를 같이 쓴다.
"""

from __future__ import annotations

from datetime import datetime
from html import escape

from pipeline.report import CSS, GROUP, GROUP_NAME, JUDGE_NAMES, TYPE_NAME

RANK = {"correct": 2, "partial": 1}  # 틀림 · 모른다고 함 · 판정 실패는 0
BAD = ("wrong", "missed")
CARE = "질문과 문서 내용이 그대로 들어 있어요. 회사 밖으로 보낼 때는 한 번 더 확인해 주세요."
# 칸 이름, 제목, 처음부터 펼쳐 둘까
SECTIONS = [
    ("worse", "나빠진 질문", True),
    ("better", "좋아진 질문", True),
    ("bad", "그대로 틀린 질문", False),
    ("etc", "그대로 부분 · 채점 안 된 질문", False),
    ("good", "그대로 맞은 질문", False),
]
MORE_CSS = """
.up{color:var(--correct);font-weight:600}.dn{color:var(--wrong);font-weight:600}
.two>div{border-top:3px solid var(--c);padding-top:10px}.two .why{margin:10px 0 0}
"""


def _group(side: dict) -> str | None:
    return GROUP.get(side.get("verdict"))


def change(pair: dict) -> str:
    """질문 하나가 어떻게 바뀌었나: SECTIONS의 칸 이름."""
    a, b = _group(pair["before"]), _group(pair["after"])
    diff = RANK.get(b, 0) - RANK.get(a, 0)
    if diff:
        return "better" if diff > 0 else "worse"
    return "good" if b == "correct" else "bad" if b in BAD else "etc"


def rows(pairs: list[dict]) -> list[tuple[str, int, int, int, str]]:
    """점수 표: (이름, 이전, 이후, 좋은 방향, 단위). 화면의 표와 같은 셈법."""
    sides = [[_group(p[k]) for p in pairs] for k in ("before", "after")]
    n = len(pairs)
    count = lambda want: [sum(g in want for g in side) for side in sides]
    # 화면(Math.round)과 같은 반올림
    rate = [int(100 * c / n + 0.5) if n else 0 for c in count(("correct",))]
    out = [
        ("정답률", *rate, 1, "%"),
        ("오답", *count(BAD), -1, ""),
        ("부분", *count(("partial",)), -1, ""),
        ("판정 실패", *count((None,)), -1, ""),
    ]
    for t in dict.fromkeys(p.get("type") for p in pairs if p.get("type")):
        bad = [
            sum(p.get("type") == t and _group(p[k]) in BAD for p in pairs)
            for k in ("before", "after")
        ]
        out.append((f"{TYPE_NAME.get(t, t)} 중 오답", *bad, -1, ""))
    return out


def _side(label: str, side: dict) -> str:
    e = lambda x: escape(str(x))
    g = _group(side)
    why = f'<p class="why">{e(side["reason"])}</p>' if side.get("reason") else ""
    return (
        f'<div class="{g or "none"}"><h4>{label} <span class="tag">{GROUP_NAME[g]}</span></h4>'
        f'<div class="text">{e(side.get("answer") or "(답 없음)")}</div>{why}</div>'
    )


def _card(p: dict) -> str:
    e = lambda x: escape(str(x))
    kind = TYPE_NAME.get(p.get("type"), p.get("type") or "")
    gold = f'<p class="src">정답: {e(p["gold"])}</p>' if p.get("gold") else ""
    return (
        f'<article><div class="top"><span>{e(p["id"])}</span><span>{e(kind)}</span></div>'
        f"<h3>{e(p.get('question') or '')}</h3>"
        f'<div class="two">{_side("이전", p["before"])}{_side("이후", p["after"])}</div>{gold}</article>'
    )


def render_compare(data: dict, now: datetime | None = None) -> str:
    """data: {"a": 결과, "b": 결과, "pairs": [...]}. 결과는 name · bot · judge · modified."""
    e = lambda x: escape(str(x))
    a, b, pairs = data["a"], data["b"], data["pairs"]
    if not pairs:
        raise ValueError("겹치는 질문이 없어서 저장할 비교가 없어요")
    judge = lambda r: (
        f"{JUDGE_NAMES.get(r.get('judge'), '채점')} ({r.get('judge') or '-'})"
    )
    info = "".join(
        f"<tr><td>{label}</td><td>{e(r['name'])}</td><td>{e(r.get('bot') or '-')}</td>"
        f"<td>{e(judge(r))}</td><td>{e(r.get('modified') or '-')}</td></tr>"
        for label, r in (("이전", a), ("이후", b))
    )
    changed = [
        name for name, key in (("봇", "bot"), ("채점기", "judge")) if a[key] != b[key]
    ]
    warn = (
        '<p class="warn">봇과 채점기가 둘 다 바뀌어서 무엇 때문에 달라졌는지 알 수 없어요.</p>'
        if len(changed) > 1
        else ""
    )

    def score(name, x, y, good, unit):
        d = y - x
        css = "up" if d * good > 0 else "dn" if d else ""
        return (
            f"<tr><td>{e(name)}</td><td>{x}{unit}</td><td>{y}{unit}</td>"
            f'<td class="{css}">{d:+d}{unit}</td></tr>'
            if d
            else f"<tr><td>{e(name)}</td><td>{x}{unit}</td><td>{y}{unit}</td><td>0{unit}</td></tr>"
        )

    groups = {key: [p for p in pairs if change(p) == key] for key, *_ in SECTIONS}
    lists = "".join(
        f"<details{' open' if show else ''}><summary>{title} {len(groups[key])}개</summary>"
        f"{''.join(map(_card, groups[key]))}</details>"
        for key, title, show in SECTIONS
        if groups[key]
    )
    when = (now or datetime.now()).strftime("%Y-%m-%d %H:%M")
    return f"""<!DOCTYPE html>
<html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{e(a["name"])} → {e(b["name"])} 비교</title><style>{CSS}{MORE_CSS}</style></head><body><main>
<h1>이전과 이후 비교</h1>
<p class="sub">MARKER · 겹치는 질문 {len(pairs)}개 · {when}에 저장</p>
<p class="warn">{CARE}</p>{warn}
<h2>비교한 결과</h2>
<table><tr><th></th><th>결과</th><th>봇</th><th>채점</th><th>검사한 때</th></tr>{info}</table>
<h2>점수</h2>
<table><tr><th></th><th>이전</th><th>이후</th><th>변화</th></tr>{"".join(score(*r) for r in rows(pairs))}</table>
{lists}
</main></body></html>
"""
