"""한 사이클 조립 부품 (12/28 최종 구조, LLM은 넘겨받은 함수만 부름).

① 색인      wiki.build / load_wiki (+ 혼합 검색은 Runtime.load_docs)
② 설계서    design.plan → 주제마다 유형
③ 출제      주제마다 author3.author_doc (그 주제 쪽 ±PAD쪽만 보여 주고, 함정 확인은 등록 문서 전체)
            규칙이 겹치는 문항은 종류별 최소 개수를 채울 때까지 더 (author_quota)
④ 시험지    '사용'만 → regression suite (to_suite) + 반례 표(counters), 절반은 고객 말투로 (customer_voice)
⑤ 본 시험   Runner.regression
⑥ 강건성    맞힌 문항 → robust.build → regression 한 번 더
⑦ 탐색      틀린 문항을 씨앗으로 Runner.explore (vet가 묻기 전에 거름). 본 점수와 따로
⑧ 감사      audit.run (틀린 문항 + 반례 문항 + 맞힌 문항 표본을 강한 모델로 다시 풀기)
⑨ 지표      metrics.compute → report_html.render
"""

from __future__ import annotations

import hashlib
import json
import math
import re

from evidence.index import chunk_id

from agentic import author_whole as author_whole_mod
from agentic import robust, rules
from agentic.design import by_topic
from agentic.metrics import needs_review
from agentic.vet import similarity
from agentic.wiki import table_lines

DUP_SIM = 0.6  # 질문 글자 2-gram 겹침이 이 이상이면 같은 질문으로 봄
PAD = 1  # 주제 쪽 앞뒤로 몇 쪽 더 보여 줄지 (표 머리 · 단서 조항이 옆 쪽에 있는 일이 많음)


def window(doc_pages: list[dict], pages: list[int], pad: int = PAD) -> list[dict]:
    """문서 쪽 목록에서 pages ±pad 쪽만 (순서 유지). 못 찾으면 문서 전체."""
    want = {p + d for p in pages for d in range(-pad, pad + 1)}
    got = [p for p in doc_pages if p["page"] in want]
    return got or doc_pages


MAX_FOCUS_CLAIMS = 15


MAX_FOCUS_TABLE_LINES = 40


def topic_focus(topic: dict, doc: str, tables: list[dict] | None = None) -> str:
    """출제자에게 넘길 초점: 위키 주제 제목 + 그 문서의 주장 (점검 표시 없는 것, 쪽 번호와 함께)
    + 그 주장이 나온 쪽의 표."""
    st = [
        s
        for s in topic.get("statements", [])
        if s.get("doc") == doc and not s.get("lint")
    ]
    lines = [
        f"- ({s['page']}쪽, {s.get('kind', '')}) {s['text']}"
        for s in st[:MAX_FOCUS_CLAIMS]
    ]
    out = (
        f"위키 주제: {topic.get('title', '')} ({topic.get('category', '')})\n이 주제의 주장:\n"
        + "\n".join(lines)
    )
    at = {s["page"] for s in st}
    rows = [
        x
        for t in tables or []
        if t["doc"] == doc and t["page"] in at
        for x in table_lines(t)
    ]
    if rows:
        out += "\n이 주제 쪽의 표 (원문 그대로):\n" + "\n".join(
            rows[:MAX_FOCUS_TABLE_LINES]
        )
    return out


def author_topics(
    rows: list[dict],
    by_doc: dict[str, list[dict]],
    run_one,
    on_error=None,
    wiki: dict | None = None,
) -> list[dict]:
    """설계서 행 → 주제마다 run_one(doc, pages, types, focus) 결과(author3 결과 목록). 결과마다 topic · topicTitle을 붙임.
    wiki가 있으면 그 주제의 주장을 초점(focus)으로 넘김 (12/28: 옆 쪽 다른 주제로 빠지는 것 막기), 없으면 "".
    on_error(e) → 계속할지 (False면 멈춤, 예산 소진 등). 주제 하나가 실패해도 나머지는 계속."""
    tmap = {t["id"]: t for t in (wiki or {}).get("topics", [])}
    out: list[dict] = []
    for g in by_topic(rows):
        doc_pages = by_doc.get(g["doc"]) or []
        focus = (
            topic_focus(tmap[g["topic"]], g["doc"], wiki.get("tables"))
            if g["topic"] in tmap
            else ""
        )
        try:
            got = run_one(g["doc"], window(doc_pages, g["pages"]), g["types"], focus)
        except Exception as e:  # noqa: BLE001
            out.append(
                {
                    "ok": False,
                    "doc": g["doc"],
                    "q": None,
                    "why": f"{type(e).__name__}: {e}"[:200],
                    "flags": [],
                }
            )
            out[-1].update(topic=g["topic"], topicTitle=g["title"])
            if on_error and not on_error(e):
                break
            continue
        for r in got:
            r["topic"], r["topicTitle"], r["focused"] = (
                g["topic"],
                g["title"],
                bool(focus),
            )
        out += got
    return out


def author_whole(
    by_doc: dict[str, list[dict]],
    n: int,
    chats: dict,
    bundles: list[dict],
    differs: str = "",
) -> list[dict]:
    """문서들을 한 번에 보여 주고 n문항 (agentic.author_whole). 근거는 진짜 문서 · 쪽으로 되돌림."""
    sides = [{"doc": d, "page": p["page"]} for d, ps in by_doc.items() for p in ps]
    hint = author_whole_mod.hints(bundles)
    got = _across(
        sides,
        by_doc,
        lambda doc, ps, types, focus: author_whole_mod.write(
            doc, ps, n, chats, hint, differs
        ),
        [],
        lambda page_of: "",
    )
    for r in got:
        r["topic"], r["topicTitle"] = "", ""
    return got


def page_coverage(results: list[dict], pages: list[dict]) -> dict:
    """전체 출제의 범위: 문서 몇 쪽에서 냈나 (문서를 셋으로 나눠 앞 · 가운데 · 뒤 문항 수도)."""
    order = {(p["doc_id"], p["page"]): i for i, p in enumerate(pages)}
    used, thirds = set(), [0, 0, 0]
    for r in results:
        if r.get("disposition") != "사용":
            continue
        at = [
            order[k]
            for e in r["q"].get("evidence") or []
            if (k := (e.get("doc") or r["doc"], e["page"])) in order
        ]
        used |= set(at)
        if at:
            thirds[min(at) * 3 // len(pages)] += 1
    return {"pages": len(pages), "pagesUsed": len(used), "thirds": thirds}


LINK_OFFSET = (
    10000  # 여러 문서의 쪽을 한 번에 보여 줄 때 가상 쪽 번호 = 문서 차례 × 이 값 + 쪽
)


def pick_links(links: list[dict], limit: int) -> list[dict]:
    """출제에 쓸 관계: links 순서대로, 이미 쓴 쪽은 건너뜀."""
    out, used = [], set()
    for x in links:
        at = {(x[s]["doc"], x[s]["page"]) for s in ("a", "b")}
        if len(out) < limit and not at & used:
            out.append(x)
            used |= at
    return out


def _across(
    sides: list[dict],
    by_doc: dict[str, list[dict]],
    run_one,
    types: list[str],
    focus,
) -> list[dict]:
    """sides({doc, page})의 쪽 ±1을 가상 번호로 함께 보여 주고 run_one (출제 코드는 문서 하나의 쪽 번호로 일함),
    결과의 근거는 진짜 문서 · 쪽으로 되돌림. focus(page_of) → 출제에 넘길 글."""
    base = {d: (i + 1) * LINK_OFFSET for i, d in enumerate(sorted(by_doc))}
    seen: dict[int, dict] = {}
    for side in sides:
        doc = side["doc"]
        for p in window(by_doc[doc], [side["page"]]):
            seen[base[doc] + p["page"]] = {
                **p,
                "page": base[doc] + p["page"],
                "chunk_id": p.get("chunk_id") or chunk_id(p),
                "text": f"(문서: {doc})\n{p['text']}",
            }
    text = focus(lambda s: base[s["doc"]] + s["page"])
    got = run_one("연결", [seen[n] for n in sorted(seen)], types, text)
    real = {v: d for d, v in base.items()}

    def back(evidence):
        for e in evidence or []:
            n = e.get("page", 0)
            if n >= LINK_OFFSET:
                e["doc"], e["page"] = (
                    real[n // LINK_OFFSET * LINK_OFFSET],
                    n % LINK_OFFSET,
                )

    for r in got:
        back((r.get("point") or {}).get("evidence"))
        ev = (r.get("q") or {}).get("evidence") or []
        back(ev)
        r["doc"] = ev[0].get("doc", sides[0]["doc"]) if ev else sides[0]["doc"]
    return got


def _failed(doc: str, topic: str, title: str, e: Exception) -> dict:
    return {
        "ok": False,
        "doc": doc,
        "q": None,
        "why": f"{type(e).__name__}: {e}"[:200],
        "flags": [],
        "topic": topic,
        "topicTitle": title,
    }


def author_links(
    links: list[dict],
    by_doc: dict[str, list[dict]],
    run_one,
    on_error=None,
    limit: int = 4,
) -> list[dict]:
    """관계마다 run_one(doc, pages, ["근거 연결"], focus) → 다중홉 문항."""
    out: list[dict] = []
    for x in pick_links(links, limit):

        def focus(page_of, x=x):
            where = "\n".join(
                f"- ({page_of(s)}쪽) {s['text']}" for s in (x["a"], x["b"])
            )
            return f"두 곳이 이어지는 지점: '{x['name']}'이(가) 아래 두 곳에 나옵니다.\n{where}\n두 곳을 함께 봐야 답이 나오는 지점을 고르세요."

        try:
            got = _across([x["a"], x["b"]], by_doc, run_one, ["근거 연결"], focus)
        except Exception as e:  # noqa: BLE001
            out.append(_failed(x["a"]["doc"], x["id"], x["name"], e))
            if on_error and not on_error(e):
                break
            continue
        for r in got:
            r["topic"], r["topicTitle"], r["link"] = x["id"], x["name"], x["id"]
        out += got
    return out


def author_rules(
    combos: list[dict],
    by_doc: dict[str, list[dict]],
    run_one,
    check,
    on_error=None,
) -> list[dict]:
    """규칙 셋이 함께 걸리는 사례(agentic.rules.combos)마다 문항 하나. check(q, combo) → 답에 꼭 필요한 규칙 이름들:
    둘 미만이면 겹치는 질문이 아니라 제외, 확인을 못 하면(None) 사람 확인."""
    out: list[dict] = []
    for c in combos:
        sides = [c["base"], *c["modifiers"]]
        money = c["base"]["kind"] == "금액 · 비율"
        try:
            got = _across(
                sides,
                by_doc,
                run_one,
                ["계산" if money else "조건 적용"],
                lambda page_of, c=c: rules.focus(c, page_of),
            )
            for r in got:
                r["topic"], r["topicTitle"], r["rule"] = c["id"], c["title"], c["id"]
                r["ruleParts"] = [c["base"], *c["modifiers"]]
                if r.get("disposition") != "사용":
                    continue
                need = check(r["q"], c)
                r["rulesNeeded"] = need
                if need is None:
                    r["disposition"] = "사람 확인"
                    r["why"] = "규칙이 걸리는지 확인하지 못함"
                elif len(need) < 2:
                    r["disposition"], r["ok"] = "제외", False
                    r["why"] = f"규칙이 겹치지 않음 (꼭 필요한 규칙: {need})"
        except Exception as e:  # noqa: BLE001
            out.append(_failed(c["base"]["doc"], c["id"], c["title"], e))
            if on_error and not on_error(e):
                break
            continue
        out += got
    return out


def quota(results: list[dict], bundles: list[dict]) -> dict:
    """시험지에 쓸 문항이 규칙 종류별 최소 개수와 '함께 봐야 하는 문항' 비율을 채웠나.
    규칙 문항은 정답에 꼭 필요하다고 확인된 규칙(rulesNeeded)만 셈. rules = 그 종류의 규칙이 문서에 몇 개 있나."""
    ok = [r for r in results if r.get("disposition") == "사용" and r.get("q")]
    got = dict.fromkeys(rules.QUOTA, 0)
    joint = 0
    for r in ok:
        kinds = set(r.get("rulesNeeded") or [])
        if r["q"].get("type") == "예외 판단":
            kinds.add("예외")
        for k in kinds & set(got):
            got[k] += 1
        joint += bool(r.get("rulesNeeded")) or r["q"].get("intent") == "다중홉"
    have = {
        k: sum(
            m["type"] == k and rules.usable(m) for b in bundles for m in b["modifiers"]
        )
        for k in got
    }
    # 시험지가 n개일 때 k개를 더해 (joint + k) / (n + k) >= SHARE가 되는 가장 작은 k
    lack = max(0, math.ceil((rules.SHARE * len(ok) - joint) / (1 - rules.SHARE)))
    return {
        "kinds": {
            k: {"want": rules.QUOTA[k], "got": got[k], "rules": have[k]} for k in got
        },
        "joint": joint,
        "total": len(ok),
        "lack": lack,
    }


def rule_results(results: list[dict], items: list[dict]) -> list[dict]:
    """규칙 묶음마다 무엇을 물었고 봇이 어땠나 → [{title, parts, items: [{qid, question, state}]}] (틀린 것 먼저).
    어느 규칙을 빠뜨렸는지까지는 모름: '이 규칙들이 함께 걸린 질문'의 결과일 뿐임."""
    parts = {r["rule"]: r for r in results if r.get("rule") and r.get("ruleParts")}
    out = []
    for rid, r in parts.items():
        asked = []
        for it in items:
            if it.get("topic") != rid or it.get("error") or not it.get("verdict"):
                continue
            state = (
                "확인 필요"
                if needs_review(it)
                else "맞음"
                if it["verdict"].get("verdict") in GOOD
                else "틀림"
            )
            asked.append({"qid": it["qid"], "question": it["question"], "state": state})
        if asked:
            rows = [
                {
                    k: x.get(k, "기본" if k == "type" else "")
                    for k in ("type", "text", "doc", "page")
                }
                for x in r["ruleParts"]
            ]
            out.append({"title": r["topicTitle"], "parts": rows, "items": asked})
    return sorted(out, key=lambda x: all(i["state"] != "틀림" for i in x["items"]))


MORE_ROUNDS = 2  # 모자란 종류를 채우려고 더 만들어 보는 횟수


def author_quota(
    results: list[dict], bundles: list[dict], author, first: int
) -> list[dict]:
    """규칙이 겹치는 문항을 first개 만들고, 종류별 최소 개수 · 비율이 모자라면 모자란 만큼 더 (최대 MORE_ROUNDS번).
    검사에서 떨어지는 문항이 있어 한 번에 다 안 채워짐. author(combos) → 결과 목록. 쓸 묶음이 없으면 멈춤."""
    out: list[dict] = []
    used: set[str] = set()
    for i in range(1 + MORE_ROUNDS):
        now = quota(results + out, bundles)
        short = {
            k: v["want"] - v["got"]
            for k, v in now["kinds"].items()
            if v["got"] < v["want"] and v["rules"]
        }
        n = max(now["lack"], math.ceil(sum(short.values()) / 2))  # 사례 하나에 규칙 둘
        if i == 0:
            n = max(n, first)
        picks = rules.combos(bundles, n, short, used) if n else []
        if i and short:  # 더 만들 때는 모자란 종류가 든 것만 (비율만 모자라면 아무거나)
            need = [
                c for c in picks if {m["type"] for m in c["modifiers"]} & set(short)
            ]
            picks = need or (picks if now["lack"] else [])
        if not picks:
            break
        got = author(picks)
        out += got
        if any(str(r.get("why", "")).startswith("BudgetExceeded") for r in got):
            break
    return out


VOICE_SHARE = 0.5  # 본 시험 문항 중 고객 말투로 묻는 비율


def customer_voice(suite: dict, chat, chat_check, dropped: list | None = None) -> int:
    """시험지의 절반이 고객 말투가 되게 바꿈 → 고객 말투 문항 수 (이미 고객 말투(L2)인 것 포함). 정답 · 근거는 그대로, 원래 질문은 doc_question에.
    뜻이 바뀌었다고 나오면(robust.rephrase) 안 바꾸고 다른 문항으로 채움. 유형마다 고르게 섞고, 정답이 없는
    '문서에 없음'은 뜻이 같은지 확인할 수 없어 그대로 둠."""
    qs = suite["questions"]
    turn: dict[str, int] = {}
    order = []
    for q in qs:
        if q.get("intended") and q.get("level") != "L2":
            turn[q["skill"]] = turn.get(q["skill"], 0) + 1
            order.append((turn[q["skill"]], len(order), q))
    pool = [q for _, _, q in sorted(order, key=lambda x: x[:2])]
    already = sum(q.get("level") == "L2" for q in qs)
    goal = already + min(max(0, math.ceil(len(qs) * VOICE_SHARE) - already), len(pool))
    done = already
    while pool and done < goal:
        n = goal - done
        picks, pool = pool[:n], pool[n:]
        kept, failed = robust.rephrase(chat, chat_check, picks)
        for q, new in kept:
            q["doc_question"], q["question"], q["level"] = q["question"], new, "L2"
        suite["hash"] = suite_hash(qs)  # 도중에 멈춰도 지금 질문과 맞게
        done += len(kept)
        if dropped is not None:
            dropped += [
                {"qid": q["qid"], "question": new, "why": f"뜻이 바뀜: {lost}"}
                for q, new, lost in failed
            ]
    return done


def _flip(r: dict) -> dict:
    f = (r.get("point") or {}).get("flip") or {}
    ev = f.get("evidence") or []
    quote = " / ".join(
        e.get("quote", "") for e in ev if isinstance(e, dict) and e.get("quote")
    )
    return {"change": f.get("change", ""), "after": f.get("after", ""), "quote": quote}


def to_suite(results: list[dict], suite_id: str, title: str = "") -> tuple[dict, dict]:
    """author3 결과의 '사용' 문항 → (regression suite, {qid: 반례}). qid는 Q001부터."""
    qs, counters, skipped = [], {}, []
    for r in results:
        if r.get("disposition") != "사용" or not r.get("q"):
            continue
        q = r["q"]
        ev = q.get("evidence") or []
        # 주제가 달라도 출제자가 같은 옆 쪽에서 같은 질문을 낼 수 있음 (12/28 E2E: T001 · T127 둘 다 '해지 3년 부활')
        dup = next(
            (
                x["qid"]
                for x in qs
                if similarity(x["question"], q["question"]) >= DUP_SIM
                or x["answer_key"] == _key(q)
            ),
            "",
        )
        if dup:
            skipped.append(
                {
                    "question": q["question"],
                    "duplicateOf": dup,
                    "topic": r.get("topic", ""),
                }
            )
            continue
        qid = f"Q{len(qs) + 1:03d}"
        qs.append(
            {
                "qid": qid,
                "question": q["question"],
                "clarify_with": "",
                "origin": "suite",
                "intended": "" if q["type"] == "문서에 없음" else q["answer"],
                "intended_quote": " / ".join(e.get("quote", "") for e in ev),
                "chunk_id": (ev[0].get("chunkId") if ev else "") or "",
                "chunk_ids": list(
                    dict.fromkeys(e["chunkId"] for e in ev if e.get("chunkId"))
                ),
                "level": "L2"
                if r.get("whole")
                else "",  # 전체 출제는 처음부터 고객 말투
                "persona": "",
                "skill": q["type"],
                "doc": r["doc"],
                "topic": r.get("topic", ""),
                "intent": q.get("intent", ""),
                "parent": None,
                "finding": None,
                "answer_key": _key(q),
            }
        )
        f = _flip(r)
        if f["change"].strip() and f["after"].strip():
            counters[qid] = f
    for x in qs:
        x.pop("answer_key")
    s = {
        "suite_id": suite_id,
        "from_run": None,
        "title": title,
        "personas": [],
        "questions": qs,
    }
    s["hash"] = suite_hash(qs)
    s["skippedDuplicates"] = skipped
    return s, counters


def _key(q: dict) -> tuple:
    """같은 근거 인용 + 같은 답이면 같은 문항."""
    quotes = tuple(
        sorted(re.sub(r"\s+", "", e.get("quote", "")) for e in q.get("evidence") or [])
    )
    return (quotes, re.sub(r"\s+", "", q.get("answer", "")))


def suite_hash(qs: list[dict]) -> str:
    return hashlib.sha256(
        json.dumps(qs, ensure_ascii=False, sort_keys=True).encode()
    ).hexdigest()[:16]


GOOD = {"grounded", "unknown_ok", "clarified"}


def passed(items: list[dict], questions: list[dict]) -> list[dict]:
    """본 시험에서 맞힌 문항의 시험지 질문 (강건성 출발점)."""
    ok = {
        it["qid"]
        for it in items
        if not it.get("error")
        and (it.get("verdict") or {}).get("verdict") in GOOD
        and not needs_review(it)  # 맞았는지 확실하지 않은 문항은 바꿔 묻지 않음
    }
    return [q for q in questions if q["qid"] in ok]


DOC_SEEDS = 3  # Runner.seed_from_docs의 기본 개수


def explore_total(n: int, seeds: list[dict]) -> int:
    """탐색 문항 한도 = 시작 질문(틀린 문항 다시 묻기, 없으면 문서에서 3개) + 에이전트가 정하는 n개.
    시작 질문까지 n에 세면 n이 3 이하일 때 에이전트가 한 번도 고르지 못하고 끝났음 (12/28 실행)."""
    return n + (len(seeds) or DOC_SEEDS)


def seeds_from_wrong(items: list[dict], n: int) -> list[dict]:
    """틀린 문항 → 탐색 씨앗 (explore seeds 모양). 함정 문항은 빼고, 앞에서부터 n개."""
    out = []
    for it in items:
        v = (it.get("verdict") or {}).get("verdict")
        if it.get("error") or v in GOOD or not it.get("intended"):
            continue
        out.append(
            {
                "id": f"S{len(out) + 1:03d}",
                "text": it["question"],
                "intended": it["intended"],
                "intended_quote": it.get("intended_quote", ""),
                "chunk_id": it.get("chunk_id", ""),
                "skill": it.get("skill", ""),
            }
        )
        if len(out) >= n:
            break
    return out
