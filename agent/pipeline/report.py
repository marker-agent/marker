"""판정을 점수 요약과 리포트 HTML로 바꾼다.

점수 세는 법은 docs/evaluation.md를 따른다.
- 맞음: grounded · unknown_ok · clarified / 부분: partial / 틀림: contradiction · hallucination / 모른다고 함: missed
- 정답률(correctRate) = 맞음 ÷ 채점한 수. 점수(score)는 부분을 0.5로 센다
- 오답률(wrongRate) = (틀림 + 모른다고 함) ÷ 채점한 수
- 봇 호출이 실패한 답은 missed로 세고(judging.md), 정답이 없어 채점 못 한 질문은 뺀 수를 따로 적는다
"""

from __future__ import annotations

import re
from datetime import datetime
from html import escape

from judge.highlight import find
from judge.numbers import VALUE_RE
from judge.rule import DATE_RE, TIME_RE

GROUP = {
    "grounded": "correct",
    "unknown_ok": "correct",
    "clarified": "correct",
    "partial": "partial",
    "contradiction": "wrong",
    "hallucination": "wrong",
    "missed": "missed",
}
GROUP_NAME = {
    "wrong": "틀림",
    "missed": "모른다고 함",
    "partial": "부분",
    "correct": "맞음",
    None: "채점 안 함",
}
ORDER = ["wrong", "missed", "partial", "correct", None]  # 고칠 것이 먼저 보이게
TYPE_NAME = {
    "short": "바로 찾기",
    "condition": "조건 따지기",
    "trap": "문서에 없는 것",
    "ambiguous": "애매한 질문",
    "false_premise": "틀린 말 바로잡기",
}


# 사람에게 보일 채점기 이름 (12/23 조영동). 명령 · 파일에서는 그대로 m0 · m1 · m2
JUDGE_NAMES = {
    "m0": "규칙 채점",
    "m1": "AI 채점 (숫자 대조 없이)",
    "m2": "AI 채점",
}


def _count(groups: list[str]) -> dict:
    return {g: groups.count(g) for g in ("correct", "partial", "wrong", "missed")}


def build_report(
    bot: dict,
    questions: list[dict],
    answers: list[dict],
    verdicts: list[dict],
    *,
    question_set: str,
    marker_version: str,
    started: datetime,
    stopped: str | None = None,
) -> dict:
    by_id = {str(v["questionId"]): v for v in verdicts}
    turns = []
    for a in answers:
        v = by_id.get(str(a["id"]))
        turns.append(
            {
                "questionId": a["id"],
                "type": a.get("type") or "short",
                "question": a["question"],
                "answer": a.get("answer"),
                "error": a.get("error"),
                "verdict": v["verdict"] if v else None,
                # 판정 실패(verdict null, m1 · m2)는 점수에서 빼고 "채점 안 함"으로
                "group": GROUP.get(v["verdict"]) if v else None,
                "reason": v["reason"] if v else "정답이 없어서 맞춰 볼 수 없음",
                "flags": v["flags"] if v else [],
                # 색칠할 값: highlights(AI가 짚은 구절) · factsMatched · factsMissing(m0) · numbersMissing · numbersExtra(m2)
                **mark_words(v),
                "expectedAnswer": a.get("gold_answer") or None,
                "expectedSource": {
                    "source": a["gold_source"],
                    "pages": a.get("gold_pages") or [],
                }
                if a.get("gold_source")
                else None,
                "botSources": [
                    {"source": s.get("source"), "page": s.get("page")}
                    for s in a.get("sources") or []
                ],
                "latencyMs": a.get("latency_ms"),
                # m4 되묻기 (#170): 대화로 물었으면 대화 모든 줄. 한 번만 물었으면 None
                "dialogue": [{"role": x["role"], "text": x["text"]} for x in a["turns"]]
                if a.get("turns")
                else None,
                "clarifyCount": a.get("clarifyCount", 0),
            }
        )

    groups = [t["group"] for t in turns if t["group"]]
    n, c = len(groups), _count(groups)
    ratio = lambda x: round(x / n, 3) if n else None
    types = [t for t in TYPE_NAME if any(x["type"] == t for x in turns)]
    types += sorted({t["type"] for t in turns} - set(TYPE_NAME))
    return {
        "markerVersion": marker_version,
        "bot": {"name": bot["name"], "version": bot["version"]},
        "questionSet": question_set,
        "startedAt": started.isoformat(timespec="seconds"),
        "stopped": stopped,
        "summary": {
            "total": len(questions),
            "answered": sum(not a.get("error") for a in answers),
            "judged": n,
            **c,
            "correctRate": ratio(c["correct"]),
            "score": ratio(c["correct"] + c["partial"] * 0.5),
            "wrongRate": ratio(c["wrong"] + c["missed"]),
            "botFailed": sum(bool(a.get("error")) for a in answers),
            "notJudged": len(turns) - n,  # 정답이 없어서 채점 못 함
            "notAsked": len(questions) - len(answers),  # 중간에 멈춰서 못 물음
        },
        "byType": [
            {
                "type": t,
                "total": sum(x["type"] == t and x["group"] is not None for x in turns),
                **_count([x["group"] for x in turns if x["type"] == t]),
            }
            for t in types
        ],
        "turns": turns,
    }


# ── HTML ─────────────────────────────────────────────────────
# 봇 답과 질문은 남이 쓴 글이라 화면에 넣기 전에 모두 escape한다 (답에 <script>가 있어도 글자로만 보이게)

CSS = """
:root{--ink:#1a1d23;--mute:#5f6673;--line:#dfe2e8;--bg:#f4f5f8;--card:#fff;
--correct:#12805c;--correct-bg:#d3f3e4;--partial:#b86200;--partial-bg:#ffe9b8;--wrong:#c02b2b;--wrong-bg:#ffd9d6;--missed:#5b47b8;--missed-bg:#e4dffb}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.65 "Pretendard","Apple SD Gothic Neo","Malgun Gothic",sans-serif;word-break:keep-all;overflow-wrap:anywhere}
main{max-width:1000px;margin:0 auto;padding:40px 20px 80px}
h1{font-size:26px;margin:0 0 4px}h2{font-size:19px;margin:44px 0 12px}
.sub,.note{color:var(--mute);font-size:14px;margin:0}
.warn{background:var(--partial-bg);border-radius:6px;padding:12px 16px;margin:20px 0 0;font-size:15px}
.score{margin:28px 0 10px}.score b{font-size:64px;line-height:1.1;font-weight:700}
.bar{display:flex;gap:3px;height:22px;margin:0 0 12px}.bar i{border-radius:3px;min-width:6px}
.counts{display:flex;flex-wrap:wrap;gap:6px 26px;margin:0 0 14px;padding:0;list-style:none}
.counts strong{font-size:22px;margin-left:6px}
.correct{--c:var(--correct);--b:var(--correct-bg)}.partial{--c:var(--partial);--b:var(--partial-bg)}
.wrong{--c:var(--wrong);--b:var(--wrong-bg)}.missed{--c:var(--missed);--b:var(--missed-bg)}.none{--c:var(--mute);--b:var(--line)}
.bar i{background:var(--c)}.counts li{color:var(--c);font-weight:600}
.key{display:flex;flex-wrap:wrap;gap:4px 18px;font-size:14px;color:var(--mute);margin:0 0 14px}
mark{color:inherit;border-radius:3px;padding:1px 3px;font-weight:600}
mark.hit,mark.right{background:var(--correct-bg);color:#0b5c41}mark.miss,mark.wrong{background:var(--wrong-bg);color:#9c1f1f}mark.extra{background:var(--partial-bg);color:#7a4200}
table{border-collapse:collapse;width:100%;background:var(--card);font-size:15px}
th,td{border-bottom:1px solid var(--line);padding:9px 12px;text-align:right}th:first-child,td:first-child{text-align:left}
th{font-weight:600;color:var(--c,var(--mute))}
article{background:var(--card);border:1px solid var(--line);border-radius:6px;padding:18px 20px;margin:0 0 16px}
.top{display:flex;flex-wrap:wrap;gap:4px 12px;align-items:center;font-size:14px;color:var(--mute)}
.tag{color:#fff;background:var(--c);font-weight:600;border-radius:6px;padding:2px 11px}
h3{font-size:18px;margin:10px 0 10px}
.why{background:var(--b);border-radius:6px;padding:9px 14px;margin:0 0 14px;font-size:15px}
.talk{margin:0 0 14px;font-size:14px}.talk ol{margin:6px 0 0;padding-left:20px}.talk li{margin:3px 0}
.two{display:grid;grid-template-columns:1fr 1fr;gap:20px}
h4{font-size:14px;color:var(--mute);margin:0 0 4px;font-weight:600}
.text{white-space:pre-wrap;font-size:15px}
.src{color:var(--mute);font-size:13px;margin:8px 0 0}
summary{cursor:pointer;font-size:19px;font-weight:700;margin:44px 0 12px}
@media(max-width:680px){.two{grid-template-columns:1fr}.score b{font-size:52px}th,td{padding:8px 6px}}
"""


def _pct(x: float | None) -> str:
    return "-" if x is None else f"{x:.0%}"


# 형광펜: 글을 [글 조각, 색] 목록으로 나눈다. 색이 없는 조각은 None. marker ui(ui/dashboard.py)도 같은 함수를 쓴다
Parts = list[tuple[str, str | None]]


def _fact_parts(text: str, hit: list[str], miss: list[str]) -> Parts:
    """m0 핵심값: 봇 답에 있는 것은 hit(초록), 빠진 것은 miss(빨강)."""
    kind = {**{w: "miss" for w in miss}, **{w: "hit" for w in hit}}
    if not kind:
        return [(text, None)]
    words = "|".join(re.escape(w) for w in sorted(kind, key=len, reverse=True))
    # "30일"이 "130일" 안에서 칠해지지 않게
    pieces = re.split(rf"((?<![\d.,])(?:{words})(?!\d))", text)
    return [(p, kind.get(p)) for p in pieces if p]


def _number_parts(text: str, words: list[str], css: str) -> Parts:
    """m2 대조가 찾은 숫자 · 날짜.

    글자만 찾으면 "1"이 "1월 1일" 안에서 칠해지므로, 대조할 때 쓴 정규식(날짜 · 시간 먼저, 그다음 숫자)으로
    같은 조각을 다시 찾아 통째로 맞는 것만 칠한다. 근거 번호 [1]은 값이 아니라 안 칠한다."""
    taken = [m.span() for m in re.finditer(r"\[\d+\]", text)]
    found = []
    for rx in (DATE_RE, TIME_RE, VALUE_RE):
        for m in rx.finditer(text):
            start, end = m.span()
            if any(start < b and a < end for a, b in taken):
                continue
            taken.append((start, end))
            quoted = max(start - 1, 0)  # '21년처럼 따옴표까지가 값인 연도
            if m.group(0).strip() in words:
                found.append((start, end))
            elif text[quoted:end].strip() in words:
                found.append((quoted, end))
    parts, at = [], 0
    for start, end in sorted(found):
        parts += [(text[at:start], None), (text[start:end], css)]
        at = end
    return [(p, c) for p, c in [*parts, (text[at:], None)] if p]


def _span_parts(text: str, spots: list[tuple[int, int]], css: str) -> Parts:
    """AI가 짚은 자리. 겹치는 자리는 앞의 것만."""
    parts, at = [], 0
    for start, end in sorted(set(spots)):
        if start < at:
            continue
        parts += [(text[at:start], None), (text[start:end], css)]
        at = end
    return [(p, c) for p, c in [*parts, (text[at:], None)] if p]


def mark_words(verdict: dict | None) -> dict:
    """판정 한 줄에서 칠할 값: m0은 checks의 핵심값, m2는 detail.grep의 후보(틀렸다는 확정이 아니다). m1은 모두 빈 목록.
    highlights: AI가 짚은 틀린 구절 (#300). 이 칸이 있는 판정은 이것만 칠하고, 없는 예전 판정(None)은 위 값으로 칠한다."""
    v = verdict or {}
    checks, detail = v.get("checks") or {}, v.get("detail") or {}
    grep = detail.get("grep") or []
    return {
        "highlights": detail.get("highlights"),
        "factsMatched": checks.get("facts_matched", []),
        "factsMissing": checks.get("facts_missing", []),
        "numbersMissing": [w["text"] for w in grep if w["kind"] == "missing"],
        "numbersExtra": [w["text"] for w in grep if w["kind"] == "extra"],
    }


def answer_parts(text: str, words: dict) -> Parts:
    if words["highlights"] is not None:
        return _span_parts(
            text, [(h["start"], h["end"]) for h in words["highlights"]], "wrong"
        )
    if words["numbersExtra"]:
        return _number_parts(text, words["numbersExtra"], "extra")
    return _fact_parts(text, words["factsMatched"], [])


def gold_parts(text: str, words: dict) -> Parts:
    if words["highlights"] is not None:
        spots = [find(text, h["right"]) for h in words["highlights"]]
        return _span_parts(text, [s for s in spots if s], "right")
    if words["numbersMissing"]:
        return _number_parts(text, words["numbersMissing"], "miss")
    return _fact_parts(text, words["factsMatched"], words["factsMissing"])


def _html(parts: Parts) -> str:
    """남이 쓴 글이라 조각마다 escape한 뒤에 우리 태그만 붙인다. 마지막에 **굵게** 표시도 살린다."""
    out = "".join(
        f'<mark class="{css}">{escape(p)}</mark>' if css else escape(p)
        for p, css in parts
    )
    return re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", out)


# 형광펜 색 설명: 그 묶음에 실제로 칠한 색만 보여 준다 (칠한 게 없으면 설명도 없음)
FACT_KEYS = {
    "hit": ("초록", "봇 답에도 있는 핵심값"),
    "miss": ("빨강", "봇 답에 빠진 핵심값"),
}
NUMBER_KEYS = {
    "miss": ("빨강", "정답에만 있는 숫자 · 날짜"),
    "extra": ("노랑", "봇 답에만 있는 숫자 · 날짜"),
}


# 판정에 highlights가 있을 때 (#300)
SPAN_KEYS = {
    "wrong": ("빨강", "봇 답에서 틀린 부분"),
    "right": ("초록", "정답에서 그 자리에 와야 할 부분"),
}
KEYS = {"fact": FACT_KEYS, "number": NUMBER_KEYS, "span": SPAN_KEYS}
NOTES = {
    "number": "숫자 · 날짜가 다른 곳을 찾아 칠한 거예요. 칠해졌다고 꼭 틀린 답은 아니에요.",
    "span": "틀린 답에서 AI가 짚은 부분이에요. 잘못 짚을 수도 있으니 직접 확인해 주세요.",
}


def legend(used: set[str], kind: str) -> dict:
    """kind는 KEYS의 이름. 실제로 칠한 색만: {"colors": [[색 이름, 글자, 뜻]], "note": 후보라는 안내}. 칠한 게 없으면 빈 목록."""
    keys = KEYS[kind]
    colors = [[css, *keys[css]] for css in keys if css in used]
    return {"colors": colors, "note": NOTES.get(kind, "") if colors else ""}


def _legend(cards: str, kind: str) -> str:
    got = legend(set(re.findall(r'<mark class="(\w+)">', cards)), kind)
    if not got["colors"]:
        return ""
    shown = "".join(
        f'<span><mark class="{css}">{color}</mark> {text}</span>'
        for css, color, text in got["colors"]
    )
    note = f"<span>{got['note']}</span>" if got["note"] else ""
    return f'<p class="key">{shown}{note}</p>'


def _source(items: list[tuple]) -> str:
    """근거 문서와 쪽. 같은 쪽이 여러 번 나오면 한 번만."""
    names = [
        escape(str(s)) + (f" {escape(str(p))}쪽" if p is not None else "")
        for s, p in dict.fromkeys(items)
    ]
    return f'<p class="src">근거: {" · ".join(names)}</p>' if names else ""


def _card(t: dict) -> str:
    e = lambda x: escape(str(x))
    cls = t["group"] or "none"
    if t["answer"]:
        answer = _html(answer_parts(t["answer"], t))
    else:
        answer = f"답을 받지 못함 ({e(t['error'])})" if t["error"] else "(빈 답)"
    if t["expectedAnswer"]:
        gold = _html(gold_parts(t["expectedAnswer"], t))
    else:
        gold = (
            "문서에 없는 내용이라 모른다고 해야 해요" if t["type"] == "trap" else "없음"
        )
    src = t["expectedSource"]
    gold_src = (
        [(src["source"], ", ".join(map(str, src["pages"])) or None)] if src else []
    )
    warn = (
        '<p class="warn">봇이 준 근거에 정답이 있는 쪽이 없어요. 찍어서 맞혔을 수 있어요.</p>'
        if "not_in_bot_sources" in t["flags"]
        else ""
    )
    talk = ""
    if (
        t.get("dialogue") and len(t["dialogue"]) > 2
    ):  # 되물음이 있었던 대화만 보여 줌 (마지막 봇 답은 아래 '봇 답' 칸)
        who = {"marker": "MARKER", "bot": "봇"}
        lines = "".join(
            f"<li><b>{who.get(x['role'], x['role'])}</b> {e(x['text'])}</li>"
            for x in t["dialogue"][:-1]
        )
        talk = f'<details class="talk"><summary>되묻기 {t["clarifyCount"]}번 · 대화 보기</summary><ol>{lines}</ol></details>'
    return (
        f'<article class="{cls}"><div class="top"><span class="tag">{GROUP_NAME[t["group"]]}</span>'
        f"<span>{e(t['questionId'])}</span><span>{e(TYPE_NAME.get(t['type'], t['type']))}</span></div>"
        f'<h3>{e(t["question"])}</h3><p class="why">{e(t["reason"])}</p>{talk}<div class="two">'
        f'<div><h4>봇 답</h4><div class="text">{answer}</div>{_source([(s["source"], s["page"]) for s in t["botSources"]])}</div>'
        f'<div><h4>정답</h4><div class="text">{gold}</div>{_source(gold_src)}</div></div>{warn}</article>'
    )


def render_html(r: dict) -> str:
    e = lambda x: escape(str(x))
    s = r["summary"]
    title = f"{r['bot']['name']} · {r['bot']['version']}"
    warn = []
    if r["stopped"]:
        warn.append(
            f"중간에 멈췄어요. 질문 {s['notAsked']}개는 묻지 못했어요. ({e(r['stopped'])})"
        )
    if s["botFailed"]:
        warn.append(
            f'봇이 질문 {s["botFailed"]}개에 답하지 못했어요. "모른다고 함"으로 셌어요.'
        )
    if s["notJudged"]:
        warn.append(
            f"질문 {s['notJudged']}개는 정답이 없어서 채점하지 못했어요. 점수에서 뺐어요."
        )
    ambiguous = sum(
        t["type"] == "ambiguous" and not t.get("dialogue") for t in r["turns"]
    )
    if ambiguous:  # 대화로 묻지 않은(--clarify 없이 돌린) 애매한 질문만
        warn.append(
            f"애매한 질문 {ambiguous}개는 대화 없이 한 번만 물어서, 되묻기는 채점하지 못하고 정답과 글자만 맞춰 봤어요."
            " 되묻기까지 보려면 --clarify로 돌려 주세요."
        )
    turns = sorted(r["turns"], key=lambda t: ORDER.index(t["group"]))
    fix = [t for t in turns if t["group"] in ("wrong", "missed", "partial")]
    good = [t for t in turns if t["group"] == "correct"]
    skip = [t for t in turns if t["group"] is None]
    rule_only = r["markerVersion"] == "m0"
    spans = any(t["highlights"] is not None for t in r["turns"])
    kind = "span" if spans else "fact" if rule_only else "number"

    def cards(ts):
        html = "".join(map(_card, ts))
        return _legend(html, kind) + html

    how = "규칙으로만 채점해서" if rule_only else "AI가 채점해서"
    shown = ["correct", "partial", "wrong", "missed"]
    bar = "".join(f'<i class="{g}" style="flex:{s[g]}"></i>' for g in shown if s[g])
    counts = "".join(
        f'<li class="{g}">{GROUP_NAME[g]}<strong>{s[g]}</strong></li>' for g in shown
    )
    heads = "".join(f'<th class="{g}">{GROUP_NAME[g]}</th>' for g in shown)
    types = "".join(
        f"<tr><td>{e(TYPE_NAME.get(b['type'], b['type']))}</td><td>{b['total']}</td><td>{b['correct']}</td>"
        f"<td>{b['partial']}</td><td>{b['wrong']}</td><td>{b['missed']}</td></tr>"
        for b in r["byType"]
    )
    return f"""<!DOCTYPE html>
<html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{e(title)} 채점 리포트</title><style>{CSS}</style></head><body><main>
<h1>{e(title)}</h1>
<p class="sub">MARKER {e(JUDGE_NAMES.get(r["markerVersion"], "채점"))} ({e(r["markerVersion"])}) · 시험지 {e(r["questionSet"])} · 질문 {s["total"]}개 · {e(r["startedAt"][:16].replace("T", " "))}</p>
{"".join(f'<p class="warn">{w}</p>' for w in warn)}
<div class="score"><p class="sub">정답률</p><b>{_pct(s["correctRate"])}</b></div>
<div class="bar" aria-hidden="true">{bar}</div>
<ul class="counts">{counts}</ul>
<p class="note">정답률은 채점한 {s["judged"]}개 중 맞은 답의 비율이에요. {how} 판정이 틀릴 수 있으니, 고칠 답은 직접 확인해 주세요.</p>
<h2>질문 종류별</h2>
<table><tr><th>종류</th><th>채점</th>{heads}</tr>{types}</table>
<h2>고칠 답 {len(fix)}개</h2>
{cards(fix) or '<p class="note">고칠 답이 없어요.</p>'}
{f"<details><summary>맞은 답 {len(good)}개</summary>{cards(good)}</details>" if good else ""}
{f"<details><summary>채점하지 않은 질문 {len(skip)}개</summary>{cards(skip)}</details>" if skip else ""}
</main></body></html>
"""
