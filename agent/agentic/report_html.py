"""한 사이클 리포트 HTML (12/28 최종 구조 ⑨, 비개발자용 한 장).

위: 세 축 요약 카드 (정확성 · 근거 충실성 · 강건성) + 질문 품질 · 응답 시간
가운데: 유형별 정답률 (n · 95% 구간) · 오류 코드 · 답변 유보 · 강건성 세부 · 잴 수 없는 지표
아래: 문항마다 질문 · 봇 답 · 의도한 정답 · 판정 · 오류 코드 · 주장별 근거(원문 인용)
"""

from __future__ import annotations

import html
import re

from agentic.metrics import CODES, GOOD, bot_failed, error_code, needs_review
from agentic.review import review_reasons

STATUS_KO = {
    "matches_point": ("원문 맞음", "ok"),
    "supported": ("원문 맞음", "ok"),
    "contradicts_point": ("원문과 다름", "bad"),
    "contradicts_doc": ("원문과 다름", "bad"),
    "not_in_doc": ("확인 못 함", "warn"),
}
VERDICT_KO = {
    "grounded": "맞음",
    "unknown_ok": "맞음 (모른다고 바르게 답함)",
    "clarified": "맞음 (되물어 확인)",
    "partial": "일부만 맞음",
    "contradiction": "틀림",
    "hallucination": "지어냄",
    "missed": "답 못 함",
}
ORIGIN_KO = {
    "suite": "본 시험",
    "paraphrase": "바꿔 말하기",
    "repeat": "반복",
    "multiturn": "멀티턴",
    "multiturn_solo": "멀티턴 짝(한 번에)",
    "followup": "약한 부분 추가 질문",
}


RULE_TONE = {"맞음": "ok", "틀림": "bad", "확인 필요": "warn"}


def e(x) -> str:
    return html.escape(str(x if x is not None else ""))


def pct(r: dict | None) -> str:
    if not r or r.get("rate") is None:
        return "—"
    ci = r.get("ci95")
    band = (
        f" <span class=ci>({ci[0] * 100:.0f}–{ci[1] * 100:.0f}%)</span>" if ci else ""
    )
    return f"{r['rate'] * 100:.0f}%{band} <span class=n>{r['k']}/{r['n']}</span>"


def _card(title: str, big: str, lines: list[str]) -> str:
    li = "".join(f"<li>{x}</li>" for x in lines)
    return f"<div class=card><h3>{e(title)}</h3><div class=big>{big}</div><ul>{li}</ul></div>"


def _jev_line(j: dict | None) -> list[str]:
    """Jev가 확정한 답 때문에 주장 분석 범위가 줄었거나 LLM과 갈린 것만 적음."""
    if not j:
        return []
    if j.get("shadow"):
        off = j["disagree"]
        return [
            f"Jev는 기록만 (점수는 LLM): 확신한 답 {j['confident']}개 중 {j['confident'] - len(off)}개가 LLM과 같음"
            + (f" (다름: {e(', '.join(off))})" if off else "")
        ]
    out = []
    if j["noClaimCheck"]:
        out.append(
            f"Jev가 확정해 주장 분석을 안 한 답 {j['noClaimCheck']}개 → 위 숫자는 분석한 답만의 값 (표본 {j['sampled']}개는 분석)"
        )
    if j["disagree"]:
        out.append(
            f"Jev 확정과 LLM 판정이 다른 답 {len(j['disagree'])}개 ({e(', '.join(j['disagree']))})"
        )
    return out


def _item_row(it: dict, code: str | None) -> str:
    v = it.get("verdict") or {}
    verdict = v.get("verdict", "")
    good = verdict in GOOD and not it.get("error")
    review = needs_review(it) and not it.get("error")
    tone = "warn" if review else "ok" if good else "bad"
    label = "확인 필요" if review else VERDICT_KO.get(verdict, verdict)
    if it.get("error"):
        ours = not bot_failed(it)
        label = "채점 실패 (점수에서 뺌)" if ours else "봇 오류 (오답)"
        tone, review = ("warn" if ours else "bad"), ours
    frame = "reviewq" if review else "good" if good else "badq"
    b = v.get("b") or (v.get("llm") or {}).get("b") or {}
    claims = "".join(
        f"<li class={STATUS_KO.get(c.get('status'), ('', 'warn'))[1]}>"
        f"<b>{e(STATUS_KO.get(c.get('status'), (c.get('status'), ''))[0])}</b> {e(c.get('text'))}"
        + (
            f"<div class=quote>원문: {e(c.get('quote'))}</div>"
            if c.get("quote")
            else ""
        )
        + "</li>"
        for c in (b.get("claims") or [])
    )
    turns = ""
    if it.get("prelude"):
        turns = (
            "<div class=prelude>앞 턴: "
            + " / ".join(e(p) for p in it["prelude"])
            + "</div>"
        )
    return (
        f"<details class='q {frame}'><summary>"
        f"<span class=qid>{e(it['qid'])}</span> <span class=tag>{e(ORIGIN_KO.get(it.get('origin'), it.get('origin')))}</span>"
        f" <span class=tag>{e(it.get('skill') or '')}</span> {e(it['question'])}"
        f" <span class='verdict {tone}'>{e(label)}</span>"
        + (f" <span class=code>{e(CODES.get(code, code))}</span>" if code else "")
        + "</summary>"
        f"{turns}<div class=row><b>봇 답</b><div>{e(it.get('answer') or it.get('error') or '')}</div></div>"
        f"<div class=row><b>의도한 정답</b><div>{e(it.get('intended') or '(문서에 없음 → 모른다고 답해야 함)')}</div></div>"
        + (
            f"<div class=row><b>정답 근거</b><div class=quote>{e(it.get('intended_quote'))}</div></div>"
            if it.get("intended_quote")
            else ""
        )
        + (
            f"<div class=row><b>확인할 이유</b><div>{'<br>'.join(e(x) for x in v['tableReasons'])}</div></div>"
            if v.get("tableReasons")
            else ""
        )
        + (
            f"<div class=row><b>빠진 내용</b><div>{e(' / '.join(b.get('missingPoints') or []))}</div></div>"
            if b.get("missingPoints")
            else ""
        )
        + (
            f"<div class=row><b>주장별 근거</b><ul class=claims>{claims}</ul></div>"
            if claims
            else ""
        )
        + "</details>"
    )


def _plain(why: str) -> str:
    """확인할 이유를 개발자 말 없이: A · B → 어떤 채점인지, 판정 이름 → 한국어."""
    why = why.replace("A · B", "독립 채점 둘이")
    why = why.replace("A 이유", "원문 채점 이유").replace("A 판정", "그 판정")
    why = re.sub(r"\bA (?=[a-z])", "원문 채점 ", why)
    why = re.sub(r"\bB (?=[a-z])", "모범 답 채점 ", why)
    for k, ko in VERDICT_KO.items():
        why = re.sub(rf"\b{k}\b", ko, why)
    return why


def _to_check(items: list[dict], invalid: dict) -> str:
    """채점끼리 갈렸거나 자료가 이상해 사람이 볼 문항과 그 이유. 점수에 어떻게 셌는지도 같이."""
    rows = []
    for it in items:
        v = it.get("verdict") or {}
        out = needs_review(it)
        why = review_reasons(v)
        if v.get("intentFailed"):
            why.append("채점 하나가 실패함")
        if it["qid"] in invalid or it.get("error") or not (out or why):
            continue
        how = (
            "점수에서 뺌"
            if out
            else "맞음으로 셈"
            if v.get("verdict") in GOOD
            else "틀림으로 셈"
        )
        rows.append(
            f"<tr><td class=nw>{e(it['qid'])}</td><td>{e(it['question'])}</td><td class=nw>{how}</td>"
            f"<td>{'<br>'.join(e(_plain(w)) for w in why) or '채점끼리 엇갈림'}</td></tr>"
        )
    if not rows:
        return ""
    return (
        f"<h2>사람이 확인할 문항 {len(rows)}개</h2><p class=note>채점끼리 의견이 갈렸거나 자료가 이상한 문항이에요. "
        "자세한 답과 근거는 아래 '문항'에서 같은 번호를 보세요.</p>"
        "<table><tr><th>번호</th><th>질문</th><th class=nw>지금 점수</th><th>볼 이유</th></tr>"
        f"{''.join(rows)}</table>"
    )


def _unfinished(stages: list[dict] | None) -> str:
    """계획만큼 못 채점했거나 실패한 단계. 점수보다 먼저 보이게 맨 위에 둠."""
    out = []
    for p in stages or []:
        n, g, why = p.get("planned"), p.get("graded"), p.get("why") or ""
        if g is None:
            line = "못 함"
        elif n is not None and g < n:
            did = "다시 풀어 봄" if p["stage"] == "감사" else "채점"
            line = f"계획 {n}문항 중 {g}문항만 {did}"
        elif why:
            line = f"{g}문항까지 하고 멈춤"
        else:
            continue
        out.append(
            f"<li><b>{e(p['stage'])}: {line}</b>{' · ' + e(why) if why else ''}</li>"
        )
    if not out:
        return ""
    return (
        "<div class=unfinished><b>끝까지 못 한 단계가 있어요. 아래 점수는 채점한 문항만의 값이에요.</b>"
        f"<ul>{''.join(out)}</ul></div>"
    )


def render(
    m: dict, items: list[dict], meta: dict | None = None, invalid: dict | None = None
) -> str:
    """m = metrics.compute 결과, items = 본 시험 + 강건성 + 탐색 문항 (dict)."""
    meta = meta or {}
    invalid = invalid or {}
    acc, gr, rb, qq = (
        m["accuracy"],
        m["groundedness"],
        m["robustness"],
        m["questionQuality"],
    )
    cl = gr["claims"]
    cnt = m["counts"]
    cards = [
        _card(
            "정확성",
            pct(acc["overall"]),
            [
                f"감사 전 {pct(acc['beforeAudit'])}",
                f"확인 필요 {m['review']['count']}개 (점수에서 뺌)",
                f"봇 오류 {cnt['botErrors']}개 (본 시험은 오답으로 셈)",
                *(
                    [f"채점 실패 {cnt['gradingErrors']}개 (MARKER 쪽, 점수에서 뺌)"]
                    if cnt["gradingErrors"]
                    else []
                ),
                f"필수 정보 충족률 {acc['completeness'] * 100:.0f}% (추정)"
                if acc.get("completeness") is not None
                else "필수 정보 충족률 —",
                f"모를 때 모른다고 {pct(acc['abstention']['correctAbstention'])}",
                f"답이 있는데 거부 {pct(acc['abstention']['falseRefusal'])}",
            ],
        ),
        _card(
            "근거 충실성",
            f"{gr['groundedRate'] * 100:.0f}%"
            if gr.get("groundedRate") is not None
            else "—",
            [
                f"주장 {cl['total']}개: 원문 맞음 {cl['supported']} · 다름 {cl['contradicted']} · 확인 못 함 {cl['not_supported']}",
                f"원문과 다른 주장이 있는 답 {gr['answersWithContradiction']}개",
                f"잴 수 있었던 답 {pct(gr['measurable'])}",
            ]
            + _jev_line(m.get("jev"))
            if cl["total"]
            else ["주장을 뽑은 답이 없음", *_jev_line(m.get("jev"))],
        ),
        _card(
            "강건성",
            pct(rb["paraphrase"]),
            [
                f"바꿔 말해도 맞음 {pct(rb['paraphrase'])}",
                f"반복해도 같음 {pct(rb['repeat'])}",
                f"멀티턴 {pct(rb['multiturn'])} · 맥락 놓침 {len(rb['multiturn']['contextLoss'])}",
            ],
        ),
        _card(
            "질문 · 정답 오류율 (낮을수록 좋음)",
            pct(qq["invalidRate"]) if m.get("audit", {}).get("checked", 1) else "—",
            [
                f"감사에서 다시 푼 {m.get('audit', {}).get('checked', '—')}문항 중 MARKER 정답이 틀린 비율 (봇 점수에서 뺌)",
                f"응답 시간 중앙값 {m['latencyMs']['median'] or '—'}ms · 90% {m['latencyMs']['p90'] or '—'}ms",
            ],
        ),
    ]
    by_type = "".join(
        f"<tr><td>{e(t)}</td><td>{pct(r)}</td></tr>" for t, r in m["byType"].items()
    )
    codes = "".join(
        f"<tr><td>{e(c['label'])}</td><td>{c['count']}</td><td>{e(', '.join(c['items']))}</td></tr>"
        for c in m["errorCodes"].values()
    )
    nm = "".join(
        f"<li><b>{e(x['metric'])}</b>: {e(x['why'])}</li>" for x in m["notMeasurable"]
    )
    by_id = {it["qid"]: it for it in items}
    solo = {
        it.get("parent"): it for it in items if it.get("origin") == "multiturn_solo"
    }

    def ok(it):
        return (
            it is not None
            and (it.get("verdict") or {}).get("verdict") in GOOD
            and not it.get("error")
            and not needs_review(it)
        )

    rows = []
    for it in items:
        par = by_id.get(it.get("parent") or "")
        so = solo.get(it["qid"])
        code = error_code(it, invalid, ok(par) if par else None, ok(so) if so else None)
        rows.append(_item_row(it, code))
    inv = "".join(f"<li><b>{e(q)}</b> {e(w)}</li>" for q, w in invalid.items())
    fu = m.get("followup") or {}
    fu_rows = ""
    for r in fu.get("rounds", []):
        sig = "<br>".join(
            f"{e(x['signal'])} {e(CODES.get(x['code'], x['code']))} → {e(x['strategy'])} ({e(', '.join(x['types']))}) {x['used']}문항"
            for x in r["signals"]
        )
        found = (
            "<br>".join(
                f"<b>{e(x['qid'])}</b> ← {e(x['parent'])} {e(x['question'])}"
                for x in r["found"]
            )
            or "없음"
        )
        fu_rows += f"<tr><td>{r['round']}바퀴</td><td>{sig or '신호 없음'}</td><td>{r['asked']}</td><td>{r['wrong']}</td><td>{found}</td></tr>"
    lint = m.get("wikiLint") or {}
    lint_html = ""
    if lint:
        conf = "".join(
            f"<li>{e(c['a']['doc'])} {e(c['a']['page'])}쪽 「{e(c['a']['text'])}」 ↔ {e(c['b']['doc'])} {e(c['b']['page'])}쪽 「{e(c['b']['text'])}」: {e(c['why'])}</li>"
            for c in lint.get("conflicts", [])
        )
        lint_html = (
            f"<h2>위키 점검</h2><p class=note>주장 {lint.get('statements', '—')}개 중 표시 {lint.get('flagged', 0)}개 "
            f"(인용과 다른 말 {lint.get('faith', 0)} · 인용이 원문에 없음 {lint.get('quote', 0)}) · 빠진 쪽 다시 뽑기 {lint.get('reextractedPages', 0)}쪽. "
            f"표시된 주장은 출제 후보에서 뺐어요.</p><p><b>문서끼리 다르게 말하는 곳</b></p><ul>{conf or '<li>찾지 못함</li>'}</ul>"
        )
    doc_html = "".join(
        f"<li>{e(x['doc'])} {e(x['page'])}쪽 「{e(x['title'])}」: {e(x['why'])}</li>"
        for x in m.get("docIssues") or []
    )
    if doc_html:
        doc_html = (
            "<h2>문서의 표에서 숫자가 안 맞는 곳</h2><p class=note>봇이 아니라 원본 문서 쪽 문제일 수 있어요. "
            f"이 표에서 나온 답은 점수에서 빼고 '확인 필요'로 뒀어요.</p><ul>{doc_html}</ul>"
        )
    mix = m.get("quota") or {}
    mix_html = ""
    if mix:
        kinds = "".join(
            f"<tr><td>{e(k)}</td><td>{v['got']}</td><td>{v['want']}</td><td>{v['rules']}</td></tr>"
            for k, v in mix["kinds"].items()
        )
        mix_html = (
            f"<h2>시험지 구성</h2><p class=note>여러 규칙 · 여러 곳을 함께 봐야 답이 나오는 문항 {mix['joint']}/{mix['total']}개 · "
            f"고객 말투로 물은 문항 {mix.get('voice', 0)}개. 문서에 그 규칙이 적으면 목표를 못 채울 수 있어요.</p>"
            "<table><tr><th>규칙 종류</th><th>물은 문항</th><th>목표</th><th>문서에서 찾은 규칙</th></tr>"
            f"{kinds}</table>"
        )
    rule_rows = "".join(
        f"<tr><td><b>{e(r['title'])}</b><ul>"
        + "".join(
            f"<li><b>{e(p['type'])}</b> {e(p['text'])} <span class=n>{e(p['doc'])} {e(p['page'])}쪽</span></li>"
            for p in r["parts"]
        )
        + "</ul></td><td>"
        + "<br>".join(
            f"<span class='verdict {RULE_TONE[i['state']]}'>{e(i['state'])}</span> {e(i['qid'])} {e(i['question'])}"
            for i in r["items"]
        )
        + "</td></tr>"
        for r in m.get("rules") or []
    )
    rule_html = (
        "<h2>규칙이 겹치는 곳의 결과</h2><p class=note>문서의 기본 규칙과 그 결과를 바꾸는 규칙을 이어, 함께 적용해야 답이 나오는 질문을 했어요. "
        "틀렸을 때 어느 규칙을 빠뜨렸는지는 문항의 이유를 보세요.</p>"
        f"<table><tr><th>함께 걸리는 규칙</th><th>물은 질문과 결과</th></tr>{rule_rows}</table>"
        if rule_rows
        else ""
    )
    cov = m.get("coverage") or {}
    cov_line = (
        f"위키 주제 {cov.get('topics')}개 중 {cov.get('topicsUsed')}개 · 분류 {cov.get('categories')}개 중 {cov.get('categoriesUsed')}개를 물음"
        if cov
        else ""
    )
    if cov.get("pages"):
        a, b, c = cov["thirds"]
        cov_line = f"문서 {cov['pages']}쪽 전체를 보고 출제 · 근거로 쓴 쪽 {cov['pagesUsed']}개 · 앞 {a} · 가운데 {b} · 뒤 {c}문항"
    head = " · ".join(f"{e(k)} {e(v)}" for k, v in meta.items())
    return f"""<!doctype html><html lang=ko><meta charset=utf-8><title>MARKER 리포트</title>
<style>
body{{font-family:system-ui,'Malgun Gothic',sans-serif;margin:24px;color:#1b1b1b;background:#fafafa}}
h1{{font-size:22px;margin:0 0 4px}} h2{{font-size:17px;margin:28px 0 8px}} .meta{{color:#666;font-size:13px}}
.cards{{display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:12px;margin-top:16px}}
.card{{background:#fff;border:1px solid #e3e3e3;border-radius:10px;padding:14px 16px}}
.card h3{{margin:0;font-size:14px;color:#555}} .big{{font-size:26px;font-weight:700;margin:6px 0}}
.card ul{{margin:0;padding-left:16px;font-size:13px;color:#444}} .ci{{font-size:12px;color:#888;font-weight:400}}
.n{{font-size:12px;color:#888;font-weight:400}}
table{{border-collapse:collapse;background:#fff;font-size:13px}} td,th{{border:1px solid #e3e3e3;padding:5px 10px;text-align:left}}
details.q{{background:#fff;border:1px solid #e3e3e3;border-left:4px solid #3a9b5c;border-radius:6px;margin:6px 0;padding:8px 12px}}
details.badq{{border-left-color:#d1453b}} summary{{cursor:pointer;font-size:14px}}
.qid{{font-family:monospace;color:#888}} .tag{{font-size:11px;background:#eef;border-radius:4px;padding:1px 6px;color:#446}}
.verdict.ok{{color:#2c7a4b;font-weight:600}} .verdict.bad{{color:#c0392b;font-weight:600}}
.verdict.warn{{color:#b07a00;font-weight:600}} details.reviewq{{border-left-color:#d9a300}}
.code{{font-size:11px;background:#fde8e6;color:#a33;border-radius:4px;padding:1px 6px}}
.row{{display:grid;grid-template-columns:110px 1fr;gap:8px;margin:8px 0;font-size:13px}}
.quote{{background:#fff8d6;padding:4px 8px;border-radius:4px;font-size:12px;color:#5a4a00;margin-top:3px}}
.claims{{margin:0;padding-left:16px}} .claims li{{margin:3px 0}} .claims .ok b{{color:#2c7a4b}} .claims .bad b{{color:#c0392b}} .claims .warn b{{color:#b07a00}}
.unfinished{{background:#fff4d6;border:1px solid #d9a300;border-radius:8px;padding:10px 14px;margin-top:12px;font-size:14px}} .unfinished ul{{margin:6px 0 0;padding-left:18px}}
.nw{{white-space:nowrap}} .prelude{{font-size:12px;color:#666;margin-top:6px}} .note{{font-size:12px;color:#777}}
</style>
<h1>MARKER 검증 리포트</h1><div class=meta>{head}</div><div class=meta>{e(cov_line)}</div>
{_unfinished(m.get("progress"))}
<div class=cards>{"".join(cards)}</div>
<p class=note>정답률은 감사에서 의도한 정답이 틀렸다고 나온 문항과 '확인 필요'(출제 의도와는 다른데 독립 채점은 맞다고 한 답)를 뺀 값이에요. 봇이 답을 못 준 문항은 오답으로 셌어요 (감사 전 점수도 같이 적음). 괄호는 95% 신뢰구간이라 문항 수가 적으면 넓어요.
근거 충실성의 '확인 못 함'은 MARKER가 찾은 원문 쪽에서 확인하지 못했다는 뜻이지, 문서 전체에 없다는 증명은 아니에요.</p>
{_to_check(items, invalid)}
{rule_html}
{mix_html}
<h2>유형별 정답률</h2><table><tr><th>유형</th><th>정답률</th></tr>{by_type}</table>
<h2>오류 코드</h2><table><tr><th>오류</th><th>수</th><th>문항</th></tr>{codes or "<tr><td colspan=3>없음</td></tr>"}</table>
<p class=note>오류 코드는 보이는 현상이에요. 맥락 놓침은 같은 질문을 한 번에 물으면 맞고 이어서 물을 때만 틀린 경우만 셌어요.</p>
<h2>약한 부분 추가 질문</h2><p class=note>틀린 문항의 오류 종류를 보고 같은 곳을 다른 방식으로 다시 물었어요. 본 점수에는 안 섞어요.</p>
<table><tr><th>바퀴</th><th>약점 신호 → 전략</th><th>물음</th><th>틀림</th><th>새로 찾은 약점</th></tr>{fu_rows or "<tr><td colspan=5>안 함</td></tr>"}</table>
{lint_html}
{doc_html}
<h2>질문 · 정답 자체 오류 (감사)</h2><ul>{inv or "<li>없음</li>"}</ul>
<h2>잴 수 없는 지표 (블랙박스)</h2><ul>{nm}</ul>
<h2>문항</h2>{"".join(rows)}
</html>"""
