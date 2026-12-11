"""판정을 점수 요약과 리포트 HTML로 바꾼다.

점수 세는 법은 docs/team-context.md를 따른다.
- 맞음: grounded · unknown_ok · clarified / 부분: partial / 틀림: contradiction · hallucination / 모른다고 함: missed
- 정답률(correctRate) = 맞음 ÷ 채점한 수. 점수(score)는 부분을 0.5로 센다
- 오답률(wrongRate) = (틀림 + 모른다고 함) ÷ 채점한 수
- 봇 호출이 실패한 답은 missed로 세고(judging.md), 정답이 없어 채점 못 한 질문은 뺀 수를 따로 적는다
"""

from __future__ import annotations

import re
from datetime import datetime
from html import escape

GROUP = {
    "grounded": "correct", "unknown_ok": "correct", "clarified": "correct",
    "partial": "partial",
    "contradiction": "wrong", "hallucination": "wrong",
    "missed": "missed",
}
GROUP_NAME = {"wrong": "틀림", "missed": "모른다고 함", "partial": "부분", "correct": "맞음", None: "채점 안 함"}
ORDER = ["wrong", "missed", "partial", "correct", None]  # 고칠 것이 먼저 보이게
TYPE_NAME = {"short": "짧은 질문", "condition": "조건 붙은 질문", "trap": "문서에 없는 질문", "ambiguous": "애매한 질문"}


def _count(groups: list[str]) -> dict:
    return {g: groups.count(g) for g in ("correct", "partial", "wrong", "missed")}


def build_report(bot: dict, questions: list[dict], answers: list[dict], verdicts: list[dict], *,
                 question_set: str, marker_version: str, started: datetime, stopped: str | None = None) -> dict:
    by_id = {str(v["questionId"]): v for v in verdicts}
    turns = []
    for a in answers:
        v = by_id.get(str(a["id"]))
        turns.append({
            "questionId": a["id"], "type": a.get("type") or "short", "question": a["question"],
            "answer": a.get("answer"), "error": a.get("error"),
            "verdict": v["verdict"] if v else None,
            "group": GROUP[v["verdict"]] if v else None,
            "reason": v["reason"] if v else "정답이 없어서 맞춰 볼 수 없음",
            "flags": v["flags"] if v else [],
            "expectedAnswer": a.get("gold_answer") or None,
            "expectedSource": {"source": a["gold_source"], "pages": a.get("gold_pages") or []} if a.get("gold_source") else None,
            "botSources": [{"source": s.get("source"), "page": s.get("page")} for s in a.get("sources") or []],
            "latencyMs": a.get("latency_ms"),
        })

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
            "judged": n, **c,
            "correctRate": ratio(c["correct"]),
            "score": ratio(c["correct"] + c["partial"] * 0.5),
            "wrongRate": ratio(c["wrong"] + c["missed"]),
            "botFailed": sum(bool(a.get("error")) for a in answers),
            "notJudged": len(turns) - n,                # 정답이 없어서 채점 못 함
            "notAsked": len(questions) - len(answers),  # 중간에 멈춰서 못 물음
        },
        "byType": [{"type": t, "total": sum(x["type"] == t and x["group"] is not None for x in turns),
                    **_count([x["group"] for x in turns if x["type"] == t])} for t in types],
        "turns": turns,
    }


# ── HTML ─────────────────────────────────────────────────────
# 봇 답과 질문은 남이 쓴 글이라 화면에 넣기 전에 모두 escape한다 (답에 <script>가 있어도 글자로만 보이게)

CSS = """
:root{--ink:#16181d;--mute:#666c78;--line:#dcdfe5;--bg:#f5f6f8;--card:#fff;--mark:#d8f55a}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.65 "Pretendard","Apple SD Gothic Neo","Malgun Gothic",sans-serif;word-break:keep-all;overflow-wrap:anywhere}
main{max-width:860px;margin:0 auto;padding:40px 20px 80px}
h1{font-size:26px;margin:0 0 4px}h2{font-size:19px;margin:44px 0 12px}
.sub,.note{color:var(--mute);font-size:14px;margin:0}
.warn{border-left:4px solid var(--ink);background:var(--card);padding:12px 16px;margin:20px 0 0;font-size:15px}
.score{display:flex;flex-wrap:wrap;align-items:flex-end;gap:12px 40px;margin:28px 0 14px}
.score b{font-size:64px;line-height:1;font-weight:700}
.counts{display:flex;flex-wrap:wrap;gap:4px 22px;margin:0;padding:0;list-style:none}
.counts strong{font-size:20px;margin-left:6px}
table{border-collapse:collapse;width:100%;background:var(--card);font-size:15px}
th,td{border-bottom:1px solid var(--line);padding:9px 12px;text-align:right}th:first-child,td:first-child{text-align:left}th{font-weight:500;color:var(--mute)}
article{background:var(--card);border:1px solid var(--line);border-radius:6px;padding:18px 20px;margin:0 0 14px}
.top{display:flex;flex-wrap:wrap;gap:4px 12px;align-items:center;font-size:14px;color:var(--mute)}
.tag{color:var(--ink);font-weight:600;border:1px solid var(--ink);border-radius:6px;padding:1px 9px}
.tag.wrong,.tag.missed{background:var(--ink);color:#fff}.tag.partial{background:var(--mark)}
h3{font-size:17px;margin:10px 0 12px}
dl{margin:0;display:grid;grid-template-columns:76px 1fr;gap:8px 14px}dt{color:var(--mute);font-size:14px;padding-top:2px}dd{margin:0;white-space:pre-wrap}
.src{display:block;color:var(--mute);font-size:14px}
summary{cursor:pointer;font-size:19px;font-weight:700;margin:44px 0 12px}
@media(max-width:560px){dl{grid-template-columns:1fr;gap:2px}dd{margin-bottom:10px}.score b{font-size:52px}}
"""


def _pct(x: float | None) -> str:
    return "-" if x is None else f"{x:.0%}"


def _answer(text: str) -> str:
    """봇 답을 화면용으로. escape부터 하고 나서 **굵게** 표시만 살린다 (순서를 바꾸면 봇 답의 태그가 살아남)."""
    return re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", escape(text))


def _card(t: dict) -> str:
    e = lambda x: escape(str(x))
    rows = [("봇 답", _answer(t["answer"]) if t["answer"] else f"답을 받지 못함 ({e(t['error'])})" if t["error"] else "(빈 답)")]
    gold = e(t["expectedAnswer"]) if t["expectedAnswer"] else "문서에 없는 내용이라 모른다고 해야 해요" if t["type"] == "trap" else "없음"
    if src := t["expectedSource"]:
        pages = ", ".join(str(p) for p in src["pages"])
        gold += f'<span class="src">{e(src["source"])}{f" {e(pages)}쪽" if pages else ""}</span>'
    rows += [("정답", gold), ("판정 이유", e(t["reason"]))]
    if t["botSources"]:
        seen = dict.fromkeys((s["source"], s["page"]) for s in t["botSources"])  # 같은 쪽은 한 번만
        rows.append(("봇 근거", "\n".join(e(s) + (f" {e(p)}쪽" if p is not None else "") for s, p in seen)))
    if "not_in_bot_sources" in t["flags"]:
        rows.append(("경고", "봇이 준 근거에 정답이 있는 쪽이 없어요. 찍어서 맞혔을 수 있어요"))
    body = "".join(f"<dt>{k}</dt><dd>{v}</dd>" for k, v in rows)
    return (f'<article><div class="top"><span class="tag {t["group"] or "none"}">{GROUP_NAME[t["group"]]}</span>'
            f'<span>{e(t["questionId"])}</span><span>{e(TYPE_NAME.get(t["type"], t["type"]))}</span></div>'
            f'<h3>{e(t["question"])}</h3><dl>{body}</dl></article>')


def render_html(r: dict) -> str:
    e = lambda x: escape(str(x))
    s = r["summary"]
    title = f'{r["bot"]["name"]} · {r["bot"]["version"]}'
    warn = []
    if r["stopped"]:
        warn.append(f'중간에 멈췄어요. 질문 {s["notAsked"]}개는 묻지 못했어요. ({e(r["stopped"])})')
    if s["botFailed"]:
        warn.append(f'봇이 질문 {s["botFailed"]}개에 답하지 못했어요. "모른다고 함"으로 셌어요.')
    if s["notJudged"]:
        warn.append(f'질문 {s["notJudged"]}개는 정답이 없어서 채점하지 못했어요. 점수에서 뺐어요.')
    ambiguous = sum(t["type"] == "ambiguous" for t in r["turns"])
    if ambiguous:
        warn.append(f"애매한 질문 {ambiguous}개는 되묻기를 채점하는 기능이 아직 없어서, 정답과 글자만 맞춰 봤어요.")
    turns = sorted(r["turns"], key=lambda t: ORDER.index(t["group"]))
    fix = [t for t in turns if t["group"] in ("wrong", "missed", "partial")]
    good = [t for t in turns if t["group"] == "correct"]
    skip = [t for t in turns if t["group"] is None]
    cards = lambda ts: "".join(map(_card, ts))
    types = "".join(f'<tr><td>{e(TYPE_NAME.get(b["type"], b["type"]))}</td><td>{b["total"]}</td><td>{b["correct"]}</td>'
                    f'<td>{b["partial"]}</td><td>{b["wrong"]}</td><td>{b["missed"]}</td></tr>' for b in r["byType"])
    return f"""<!DOCTYPE html>
<html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{e(title)} 채점 리포트</title><style>{CSS}</style></head><body><main>
<h1>{e(title)}</h1>
<p class="sub">MARKER {e(r["markerVersion"])} · 시험지 {e(r["questionSet"])} · 질문 {s["total"]}개 · {e(r["startedAt"][:16].replace("T", " "))}</p>
{"".join(f'<p class="warn">{w}</p>' for w in warn)}
<div class="score"><div><p class="sub">정답률</p><b>{_pct(s["correctRate"])}</b></div>
<ul class="counts"><li>맞음<strong>{s["correct"]}</strong></li><li>부분<strong>{s["partial"]}</strong></li><li>틀림<strong>{s["wrong"]}</strong></li><li>모른다고 함<strong>{s["missed"]}</strong></li></ul></div>
<p class="note">정답률은 채점한 {s["judged"]}개 중 맞은 답의 비율이에요. 규칙으로만 채점해서 판정이 틀릴 수 있으니, 고칠 답은 직접 확인해 주세요.</p>
<h2>질문 종류별</h2>
<table><tr><th>종류</th><th>채점</th><th>맞음</th><th>부분</th><th>틀림</th><th>모른다고 함</th></tr>{types}</table>
<h2>고칠 답 {len(fix)}개</h2>
{cards(fix) or '<p class="note">고칠 답이 없어요.</p>'}
{f"<details><summary>맞은 답 {len(good)}개</summary>{cards(good)}</details>" if good else ""}
{f"<details><summary>채점하지 않은 질문 {len(skip)}개</summary>{cards(skip)}</details>" if skip else ""}
</main></body></html>
"""
