"""출제 계획표 1단계: 문서 구역 뽑기 + 칸 배정 (LLM 없음, 0원). 설계는 docs/question-plan.md.

    regions(lib)  문서마다 구역 후보: 본문 · 표 · 그림 · 쪽 짝(하위 질의) · 흩어진 쪽 묶음(다중 질의)
                  · 조건 많은 쪽(변환 · 애매) · 값 많은 쪽(틀린 전제)
    make_plan()   유형 비율(mix)대로 칸을 만들고, 문서를 돌아가며 구역에서 쪽을 고르고, 페르소나 · 말투 · 길이를 배정.
                  같은 문서 · 시드 · 비율이면 늘 같은 계획 (hash로 확인)

칸 = {cell, skill, type, media, doc, pages, region, why, persona, level, length, group}
질문은 아직 안 만든다 (2단계: 유형별 레시피로 출제).
"""

from __future__ import annotations

import hashlib
import json
import random
import re

from evidence.index import chunk_id
from evidence.table_rows import parse_tables

from agentic.personas import GENERAL, GENERAL_SHARE, normalize, pick

# 유형 → (시험지 type, media, 필요한 구역). docs/question-plan.md "1. 표의 축 A"
SKILLS = {
    "질의 확장": ("short", None, "body"),
    "다중 질의": (
        "short",
        None,
        "scatter",
    ),  # 넓게 물어 흩어진 내용을 모아야 함 (12/23 정의 고침)
    "하위 질의": ("short", None, "pair"),
    "질의 변환": ("condition", None, "cond"),
    "질의 구성": ("short", "table", "table"),  # 표 행 · 열 조건 조합
    "그림 · 스캔 읽기": (
        "short",
        "image",
        "image",
    ),  # 문서 읽기(멀티모달), 질의 구성과 따로
    "함정": ("trap", None, "topic"),
    "틀린 전제": ("false_premise", None, "value"),
    "애매": ("ambiguous", None, "cond"),
    # 진단용 보조 묶음 (출제 유형 아님): 같은 의도를 말투만 바꿔 L1 · L2 · L3 세 문항
    "말투 견고성": ("short", None, "body"),
}
GROUPED = {"말투 견고성"}
# 시범 30칸 안 (docs/question-plan.md "2. 칸 배정 규칙")
DEFAULT_MIX = {
    "질의 확장": 4,
    "다중 질의": 3,
    "하위 질의": 6,
    "질의 변환": 5,
    "질의 구성": 4,
    "그림 · 스캔 읽기": 2,
    "함정": 2,
    "틀린 전제": 2,
    "애매": 2,
}
# 문서에 맞춘 비율 (12/23 하윤 결정): 기본 비율에서 출발해, 문서마다 양이 크게 다른 구역(표 · 그림)은
# 그 구역이 본문 쪽에서 차지하는 비율에 따라 늘리거나 줄인다. 기준값은 공공 10문서 실측(표 쪽 = 본문의 35%, 그림 = 10%).
# 한 번 세운 계획은 해시로 고정해 같은 문서 · 같은 봇의 회귀에 쓰므로, 문서끼리 비율이 같을 필요는 없다.
REF_SHARE = {"table": 0.35, "image": 0.10}
FACTOR_MIN, FACTOR_MAX = 0.25, 2.0
LEVELS = {"L1": 0.4, "L2": 0.4, "L3": 0.2}
LENGTHS = {"짧게": 0.5, "중간": 0.5}
GROUP_SIZE = 3  # 말투 견고성 한 묶음 = 같은 의도 · 말투만 다른 질문 3개
BODY_MIN = 300
TOC = re.compile(r"(\.\s*){5,}|·{5,}")  # 목차 쪽 (점선)
COND = re.compile(r"경우|다만|제외|예외|해당하는|이상인|미만인")
VALUE = re.compile(r"\d[\d,.]*\s*(?:일|개월|년|원|%|명|시간|분|㎡|m|dB|회|층|세)")


def _plain(p: dict) -> str:
    return p.get("text") or ""


def _is_image(p: dict) -> bool:
    s = p.get("scan") or {}
    eng = (p.get("ocr") or {}).get("engines") or {}
    read = any((v or {}).get("chars", 0) > 0 for v in eng.values())
    return bool(s.get("image_rich") or s.get("needs_ocr")) and read


def regions(lib) -> dict:
    """문서 id → {구역: [{chunk_id, page, why, (pair)}]}."""
    out: dict[str, dict[str, list]] = {}
    for p in lib.pages:
        cid, doc, text = chunk_id(p), p["doc_id"], _plain(p)
        r = out.setdefault(
            doc,
            {
                k: []
                for k in (
                    "body",
                    "table",
                    "image",
                    "pair",
                    "scatter",
                    "cond",
                    "value",
                    "topic",
                )
            },
        )
        if not r["topic"]:
            r["topic"].append(
                {"chunk_id": cid, "page": p["page"], "why": p.get("source", doc)}
            )
        if p["page"] <= 1 or TOC.search(text[:800]):
            continue
        if _is_image(p):  # 그림 쪽은 글자 층이 짧아도 OCR 글이 있으면 후보
            r["image"].append(
                {"chunk_id": cid, "page": p["page"], "why": "그림 쪽 (OCR 글 있음)"}
            )
        if len(text) < BODY_MIN:
            continue
        r["body"].append({"chunk_id": cid, "page": p["page"], "why": "본문"})
        tables = parse_tables(text)
        if tables:
            t = tables[0]
            r["table"].append(
                {
                    "chunk_id": cid,
                    "page": p["page"],
                    "why": f"표 '{t.get('title') or ' / '.join(t['header'][:3])}' 행 {len(t['rows'])}",
                }
            )
        n_cond = len(COND.findall(text))
        if n_cond >= 3:
            r["cond"].append(
                {
                    "chunk_id": cid,
                    "page": p["page"],
                    "why": f"조건 · 예외 말 {n_cond}개",
                }
            )
        n_val = len(VALUE.findall(text))
        if n_val >= 3:
            r["value"].append(
                {"chunk_id": cid, "page": p["page"], "why": f"값 {n_val}개"}
            )
    # 쪽 짝 (하위 질의): 조항 참조로 이어지는 쪽 → 없으면 같은 문서에서 내용이 가까운 다른 쪽
    for doc, r in out.items():
        for b in r["body"]:
            page = lib.get(b["chunk_id"])
            refs = [x for x in lib.follow_references(page) if x.get("doc_id") == doc]
            if refs:
                r["pair"].append(
                    {
                        "chunk_id": b["chunk_id"],
                        "page": b["page"],
                        "pair": refs[0]["chunk_id"],
                        "why": f"참조 {refs[0].get('ref', '')} → {refs[0]['chunk_id']}",
                    }
                )
                continue
            near = [
                h
                for h in lib.hybrid(_plain(page)[:400], 6)
                if h["doc_id"] == doc and h["chunk_id"] != b["chunk_id"]
            ]
            if near:
                r["pair"].append(
                    {
                        "chunk_id": b["chunk_id"],
                        "page": b["page"],
                        "pair": near[0]["chunk_id"],
                        "why": f"내용이 가까운 쪽 {near[0]['chunk_id']}",
                    }
                )
    # 흩어진 쪽 묶음 (다중 질의): 같은 문서에서 내용이 가까운데 붙어 있지 않은 쪽 2곳 이상
    # (바로 옆 쪽은 이어진 글이라 빼고, 떨어진 절에 다른 말로 흩어진 것을 노림)
    for doc, r in out.items():
        for b in r["body"]:
            page = lib.get(b["chunk_id"])
            far, taken = [], [int(b["page"])]
            for h in lib.hybrid(_plain(page)[:400], 8):
                n = int(h["page"])
                # 고른 쪽들과 모두 2쪽 이상 떨어진 것만 (서로 이어진 글이 아니게)
                if h["doc_id"] == doc and all(abs(n - t) > 1 for t in taken):
                    far.append(h)
                    taken.append(n)
                if len(far) == 2:
                    break
            if len(far) >= 2:
                r["scatter"].append(
                    {
                        "chunk_id": b["chunk_id"],
                        "page": b["page"],
                        "pair": far[0]["chunk_id"],
                        "more": [far[1]["chunk_id"]],
                        "why": f"흩어진 쪽 {far[0]['chunk_id']} · {far[1]['chunk_id']}",
                    }
                )
    return out


def _who(doc_list: list[dict] | None, people: list[dict], used: dict[str, int]) -> dict:
    """다음 칸의 페르소나. 문서마다 목록이 있으면 일반인은 계획 전체 기준으로 GENERAL_SHARE를 채우고,
    나머지는 그 문서 사람 중 덜 쓴 사람 (목록이 문서마다 달라 가중치 차례만 쓰면 일반인이 밀리기 때문, 12/23)."""
    if not doc_list:
        return pick(people, used)
    total = sum(used.values())
    gen = GENERAL["name"]
    own = [p for p in doc_list if p["name"] != gen]
    if not own or used.get(gen, 0) < GENERAL_SHARE * (total + 1):
        return next(p for p in doc_list if p["name"] == gen)
    return min(own, key=lambda p: (used.get(p["name"], 0), p["name"]))


def _weighted(weights: dict[str, float], used: dict[str, int]) -> str:
    return min(weights, key=lambda k: ((used.get(k, 0) + 1) / weights[k], k))


def adapt_mix(
    reg: dict, n: int, base: dict[str, int] | None = None
) -> tuple[dict, dict]:
    """문서 구역 수로 유형별 칸 수를 정한다 → (칸 수, 유형마다 왜 그 수인지).

    - 출발점: 기본 비율(base, 기본 DEFAULT_MIX)
    - 표 · 그림: 본문 쪽 중 그 구역 비율 / 기준값만큼 곱함 (최소 ¼배 · 최대 2배)
    - 그 구역이 문서에 없으면 0 → 남는 칸은 나머지에 비율대로
    - 있는 유형은 최소 1문항 (n이 유형 수보다 작으면 제외), 고를 수 있는 쪽 수보다 많이 주지 않음
    """
    base = dict(base or DEFAULT_MIX)
    total = {
        k: sum(len(reg[d].get(k, [])) for d in reg)
        for k in {SKILLS[s][2] for s in base}
    }
    body = max(1, total.get("body", 0) or sum(len(reg[d].get("body", [])) for d in reg))
    why, weight = {}, {}
    for s, b in base.items():
        need = SKILLS[s][2]
        avail = total.get(need, 0) if need != "topic" else len(reg)
        w, note = float(b), "기본 비율"
        if avail == 0:
            w, note = 0.0, f"문서에 '{need}' 구역이 없음 → 0"
        elif need in REF_SHARE:
            share = avail / body
            f = min(FACTOR_MAX, max(FACTOR_MIN, share / REF_SHARE[need]))
            w = b * f
            note = f"'{need}' 쪽이 본문의 {share:.0%} (기준 {REF_SHARE[need]:.0%}) → ×{f:.2f}"
        weight[s] = w
        why[s] = {"base": b, "available": avail, "weight": round(w, 3), "note": note}
    cap = {s: (n if SKILLS[s][2] == "topic" else why[s]["available"]) for s in base}
    live = [s for s in base if weight[s] > 0]
    count = {s: 0 for s in base}
    left = n
    while left > 0 and live:
        # 최대 나머지 방식: 몫의 정수 부분을 먼저 주고, 남는 칸은 버린 소수 부분이 큰 순으로 하나씩
        tw = sum(weight[s] for s in live)
        raw = {s: left * weight[s] / tw for s in live}
        given = 0
        for s in live:
            a = min(int(raw[s]), cap[s] - count[s])
            count[s] += a
            given += a
        left -= given
        for s in sorted(live, key=lambda k: (-(raw[k] - int(raw[k])), -weight[k], k)):
            if left == 0:
                break
            if count[s] < cap[s]:
                count[s] += 1
                left -= 1
        live = [s for s in live if count[s] < cap[s]]
    # 있는 유형은 최소 1 (가장 많은 유형에서 하나씩 덜어 옴)
    for s in base:
        if (
            weight[s] > 0
            and count[s] == 0
            and n >= len([k for k in base if weight[k] > 0])
        ):
            donor = max(count, key=lambda k: (count[k], k))
            if count[donor] > 1:
                count[donor] -= 1
                count[s] = 1
    for s in base:
        why[s]["count"] = count[s]
    return {s: c for s, c in count.items() if c > 0}, why


def make_plan(
    lib,
    mix: dict[str, int] | None = None,
    personas: list[dict] | None = None,
    seed: int = 42,
    n: int = 30,
    personas_by_doc: dict[str, list] | None = None,
) -> dict:
    """mix(유형별 칸 수)를 주면 그대로, 안 주면 문서에 맞춰 n칸을 나눈다 (adapt_mix)."""
    reg = regions(lib)
    mix_why = None
    if mix is None:
        mix, mix_why = adapt_mix(reg, n)
    mix = dict(mix)
    unknown = set(mix) - set(SKILLS)
    if unknown:
        raise ValueError(f"모르는 유형: {sorted(unknown)} (가능: {list(SKILLS)})")
    rng = random.Random(seed)
    docs = sorted(reg)
    people = normalize(personas)
    # 문서마다 페르소나 (suggest_personas per_doc): 그 문서 칸엔 그 문서 사람 + 일반인만
    doc_people = {d: normalize(ps) for d, ps in (personas_by_doc or {}).items()}
    per_doc = {d: 0 for d in docs}
    used_pages: set[str] = set()
    p_used: dict[str, int] = {}
    l_used: dict[str, int] = {}
    n_used: dict[str, int] = {}
    cells, short = [], []
    # 구역이 귀한 유형부터 (그림 · 표 · 짝이 먼저 자리를 잡게)
    order = sorted(mix, key=lambda s: sum(len(reg[d][SKILLS[s][2]]) for d in docs))
    for skill in order:
        typ, media, need = SKILLS[skill]
        want = mix[skill]
        slots = 1 if skill in GROUPED else want
        size = want if skill in GROUPED else 1
        for _ in range(slots):
            spot = None
            for doc in sorted(docs, key=lambda d: (per_doc[d], rng.random())):
                cands = [
                    c
                    for c in reg[doc][need]
                    if need == "topic" or c["chunk_id"] not in used_pages
                ]
                if cands:
                    spot = (doc, rng.choice(cands))
                    break
            if spot is None:
                short.append(skill)
                continue
            doc, c = spot
            per_doc[doc] += size
            if need != "topic":
                used_pages.add(c["chunk_id"])
                for extra in [c.get("pair"), *c.get("more", [])]:
                    if extra:
                        used_pages.add(extra)
            group = f"G{len(cells) + 1:02d}" if size > 1 else ""
            for k in range(size):
                who = _who(doc_people.get(doc), people, p_used)
                p_used[who["name"]] = p_used.get(who["name"], 0) + 1
                level = ["L1", "L2", "L3"][k] if size > 1 else _weighted(LEVELS, l_used)
                l_used[level] = l_used.get(level, 0) + 1
                length = _weighted(LENGTHS, n_used)
                n_used[length] = n_used.get(length, 0) + 1
                cells.append(
                    {
                        "skill": skill,
                        "type": typ,
                        "media": media,
                        "doc": doc,
                        "pages": [c["chunk_id"]]
                        + ([c["pair"]] if c.get("pair") else [])
                        + c.get("more", []),
                        "region": need,
                        "why": c["why"],
                        "persona": who["name"],
                        "level": level,
                        "length": length,
                        "group": group,
                    }
                )
    order_skill = list(SKILLS)
    cells.sort(key=lambda c: (order_skill.index(c["skill"]), c["doc"], c["pages"][0]))
    for i, c in enumerate(cells, 1):
        c["cell"] = f"C{i:02d}"
    summary = {d: {k: len(v) for k, v in reg[d].items()} for d in docs}
    plan = {
        "seed": seed,
        "mix": mix,
        "mixWhy": mix_why,  # 문서에 맞춘 비율의 근거 (직접 준 mix면 None)
        "personas": people,
        "personasByDoc": doc_people or None,
        "levels": LEVELS,
        "lengths": LENGTHS,
        "regions": summary,
        "short": short,  # 구역이 모자라 못 채운 칸
        "cells": cells,
    }
    plan["hash"] = (
        "sha256:"
        + hashlib.sha256(
            json.dumps(
                [seed, mix, people, cells], ensure_ascii=False, sort_keys=True
            ).encode()
        ).hexdigest()[:16]
    )
    return plan
