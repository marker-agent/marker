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

from agentic.personas import normalize, pick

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


def _weighted(weights: dict[str, float], used: dict[str, int]) -> str:
    return min(weights, key=lambda k: ((used.get(k, 0) + 1) / weights[k], k))


def make_plan(
    lib,
    mix: dict[str, int] | None = None,
    personas: list[dict] | None = None,
    seed: int = 42,
) -> dict:
    mix = dict(mix or DEFAULT_MIX)
    unknown = set(mix) - set(SKILLS)
    if unknown:
        raise ValueError(f"모르는 유형: {sorted(unknown)} (가능: {list(SKILLS)})")
    rng = random.Random(seed)
    reg = regions(lib)
    docs = sorted(reg)
    people = normalize(personas)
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
                who = pick(people, p_used)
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
        "personas": people,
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
