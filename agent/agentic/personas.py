"""페르소나: 누가 묻는지 (12/21 설계 · 12/22 하윤 "질문 설계할 때 다양한 페르소나로 해야 됨").

흐름
    사용자 → 자기 Agent(호스트)에게 "우리 봇은 이런 사람들이 써요" → start_explore(personas=[...])
    안 주면 suggest_personas(문서)로 후보를 만들어 호스트가 사용자에게 확인받은 뒤 넘긴다 (MARKER가 몰래 정하지 않음)

지키는 것
    - 페르소나는 '어떤 상황 · 말투로 묻는지'에만 쓴다. 채점(모범 답 · Harness)은 질문만 보고 따로 → 그대로
    - 사용자 페르소나만 쓰면 치우침 → '문서를 모르는 일반인'을 늘 GENERAL_SHARE 이상 섞음
    - 재현성: 정리한 목록을 실행 상태 · 시험지에 저장, 질문마다 누구였는지(Item.persona) 남김
    - 안전: 사용자 입력이라 데이터로만 (<persona> 태그 안, 길이 제한, 지시문은 안 따름)
"""

from __future__ import annotations

from prompts import load

from agentic.llm import S, ask_json, schema

GENERAL = {
    "name": "일반인",
    "role": "문서를 읽어 본 적 없는 일반 사용자. 용어를 모르고 자기 상황으로 묻는다",
    "weight": 1.0,
}
GENERAL_SHARE = 0.3  # 일반인 최소 비율
MAX_PERSONAS = 8
NAME_MAX, ROLE_MAX = 30, 200

PROMPTS = {"agent.persona": "v1.0"}
SUGGEST_SYSTEM = load("agent.persona", PROMPTS["agent.persona"])
SUGGEST_FMT = schema(
    "persona_suggestions",
    {
        "personas": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"name": S, "role": S, "why": S},
                "required": ["name", "role", "why"],
                "additionalProperties": False,
            },
        }
    },
)


def _clip(s, n: int) -> str:
    return " ".join(str(s or "").split())[:n]


def normalize(personas: list[dict] | None) -> list[dict]:
    """받은 목록 정리: 이름 · 역할 길이 제한, 같은 이름 하나만, 최대 8개, 가중치 > 0,
    일반인이 GENERAL_SHARE 미만이면 그 비율이 되게 덧붙이거나 늘린다. 안 주면 [일반인]."""
    out, seen = [], set()
    for p in personas or []:
        if isinstance(p, str):
            p = {"name": p}
        name = _clip(p.get("name"), NAME_MAX)
        if not name or name in seen:
            continue
        try:
            w = float(p.get("weight", 1.0))
        except (TypeError, ValueError):
            w = 1.0
        if w <= 0:
            continue
        seen.add(name)
        out.append({"name": name, "role": _clip(p.get("role"), ROLE_MAX), "weight": w})
        if len(out) >= MAX_PERSONAS:
            break
    if not out:
        return [dict(GENERAL)]
    gen = next((p for p in out if p["name"] == GENERAL["name"]), None)
    others = sum(p["weight"] for p in out if p is not gen)
    need = round(GENERAL_SHARE * others / (1 - GENERAL_SHARE), 6)
    if gen is None:
        out.append({**GENERAL, "weight": need})
    elif gen["weight"] < need:
        gen["weight"] = need
        gen["role"] = gen["role"] or GENERAL["role"]
    return out


def pick(personas: list[dict], used: dict[str, int]) -> dict:
    """다음 질문의 페르소나: 지금까지 쓴 수 대비 가중치가 가장 모자란 사람 (같은 입력이면 늘 같은 순서)."""
    return min(
        personas,
        key=lambda p: ((used.get(p["name"], 0) + 1) / p["weight"], p["name"]),
    )


def block(p: dict | None) -> str:
    """프롬프트에 넣을 모양 (데이터로만)."""
    if not p:
        return ""
    return f"<persona>{p['name']} — {p.get('role', '')}</persona>"


def suggest(chat, pages: list[dict], n: int = 4) -> list[dict]:
    """문서를 보고 실제로 이 봇에 물을 법한 사람 후보 (호스트가 사용자에게 확인받을 것). LLM 한 번."""
    body = "\n".join(
        f'<page id="{p["chunk_id"]}">\n{p["text"][:1500]}\n</page>' for p in pages
    )
    got = ask_json(chat, SUGGEST_SYSTEM, f"<n>{n}</n>\n{body}", SUGGEST_FMT)
    out = []
    for p in got.get("personas", [])[:n]:
        name = _clip(p.get("name"), NAME_MAX)
        if name and name != GENERAL["name"]:
            out.append(
                {
                    "name": name,
                    "role": _clip(p.get("role"), ROLE_MAX),
                    "why": _clip(p.get("why"), ROLE_MAX),
                    "weight": 1.0,
                }
            )
    return out
