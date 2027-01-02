"""고정 채점 Harness: Agent가 무엇을 묻든 채점은 늘 같은 방식으로.

    근거 쪽   질문으로 찾은 5쪽 + 봇 답으로 찾은 3쪽 (m3.2.4와 같은 원칙: 봇이 준 조각은 안 씀)
    채점 A    LLM 직접 채점 (agent.direct-judge)                          — 조건 · 근거 섞인 답에 강함
    채점 B    모범 답 → 사실 확인 → 코드 판정 (m3.2.4, judge.expected · grade) — 필수 누락 · 값에 강함
    채점 C    코드 방향 검사 (checks.direction_clash)                       — 전까지 ↔ 이내
    Fusion    셋 중 하나라도 틀렸다고 하면 틀림 (12/17 실험: 합집합 89% · 85~89%, A + 코드 84% · 89~94%)
    Router    A와 B가 엇갈릴 때만: 근거를 넓혀(Adaptive) A를 한 번 더 → 결과와 함께 disagree 표시 (사람 확인 후보)

판정 이름 · 사람 라벨 규칙은 docs/judging.md 그대로.
"""

from __future__ import annotations

from evidence.table_rows import check_claim
from judge.expected import make_expected, quote_close, unfence_all
from judge.grade import grade_answer, page_tags, pick_condition
from prompts import load
from prompts.fence import fence, fence_lines

from agentic.checks import denied_but_present, direction_clash
from agentic.llm import S, ask_json, schema
from agentic.rag import Library

PROMPTS = {"agent.direct-judge": "v1.0"}
DIRECT_SYSTEM = load("agent.direct-judge", PROMPTS["agent.direct-judge"])
VERDICTS = [
    "grounded",
    "partial",
    "contradiction",
    "hallucination",
    "missed",
    "unknown_ok",
]
DIRECT_FMT = schema(
    "direct_verdict",
    {
        "verdict": {"type": "string", "enum": VERDICTS},
        "reason": S,
        "evidence": S,
        "chunkId": S,
    },
)
BAD = {"partial", "contradiction", "hallucination", "missed"}
SEVERITY = {
    "contradiction": 4,
    "hallucination": 4,
    "missed": 3,
    "partial": 2,
    "unknown_ok": 0,
    "grounded": 0,
    "clarified": 0,
}
PAGE_MAX = 6000


def page_block(pages: list[dict]) -> str:
    return "\n".join(
        f'<page id="{p["chunk_id"]}">\n{p["text"][:PAGE_MAX]}\n</page>' for p in pages
    )


def _dedup(pages: list[dict]) -> list[dict]:
    seen, out = set(), []
    for p in pages:
        if p["chunk_id"] not in seen:
            seen.add(p["chunk_id"])
            out.append(p)
    return out


def cause_of(v: dict) -> str:
    """판정 원인 묶음 (약점 이름). 리포트 · Finding에 쓰는 사람 말."""
    if v.get("clash"):
        return "값의 방향이 다름"
    fin = v.get("verdict")
    b = v.get("b", {})
    if fin == "missed":
        return "답이 있는데 거절 · 되묻기만"
    if fin == "hallucination":
        return "근거 밖 단정"
    if fin == "contradiction":
        return "결론 · 값이 다름"
    if fin == "partial":
        if b.get("missingPoints"):
            return "필수 누락"
        if "side_contradiction" in b.get("flags", []):
            return "덧붙인 말이 원문과 부딪힘"
        if v.get("a", {}).get("verdict") in BAD and b.get("verdict") not in BAD:
            return "조건 · 근거를 섞음"
        return "일부만 맞음"
    return ""


class Harness:
    def __init__(
        self, library: Library, chat_a, chat_b, k_question: int = 5, k_answer: int = 3
    ):
        self.lib = library
        self.chat_a, self.chat_b = (
            chat_a,
            chat_b,
        )  # Metered로 감싼 채팅 (부품마다 비용을 따로 셈)
        self.kq, self.ka = k_question, k_answer
        self.chat_intent = (
            chat_a  # ③ 의도 채점 LLM (runtime이 따로 계량하는 채팅으로 바꿔 끼움)
        )
        # 표 행 검사 (evidence.table_rows): 켜면 주장 값이 표의 어느 행 · 열인지와 경고를 결과에 붙임.
        # 판정은 안 바꿈 (12/21, 채점 기준 변경은 차등 비교 뒤). 기본 꺼짐
        self.table_check = False
        # 모범 답 저장: (질문, 출제 쪽) → vet은 출제 쪽 없이, 채점은 출제 쪽을 넣고 (12/22 Astra 검토)
        self._expected: dict[tuple[str, str], dict] = {}
        # 말만 바꾼 질문 → 원래 질문 (모범 답을 같이 씀)
        self._same: dict[str, str] = {}
        # 탐색 질문 → 출제에 쓴 원문 쪽 id (모범 답 근거에 꼭 넣음)
        self._source: dict[str, str] = {}

    def share_expected(self, question: str, original: str):
        """말투만 바꿔 다시 묻는 질문(probe_paraphrase)은 원래 질문의 모범 답으로 채점한다.
        E2 · E2b(12/22): 거의 같은 질문에 모범 답을 따로 만들면 기준이 갈려(P009 "아니요 …" ↔ P010 "조건에 따라 달라요")
        같은 봇 답이 한쪽은 맞고 한쪽은 틀림 → 약점 '확인됨'이 잘못 올라감."""
        if question and original and question != original:
            self._same[question] = self._same.get(original, original)

    def set_source(self, question: str, chunk_id: str):
        """탐색 질문을 만들 때 쓴 원문 쪽: 모범 답을 만들 때 근거에 꼭 넣는다 (검색에 안 걸려도).
        질문 검색 5쪽에 출제 쪽이 빠지면 모범 답이 다른 조항 기준으로만 만들어질 수 있어서 넣는 안전장치.
        사람 정답 · 라벨이 아니라 MARKER가 출제 때 본 쪽. (12/22 E2b · E2에서는 출제 쪽이 이미 5쪽 안이라 바뀐 판정 0)"""
        if question and chunk_id:
            self._source[question] = chunk_id

    # 모범 답(m3.1): 질문마다 한 번 (같은 질문을 다시 채점해도 같은 기준)
    def expected(self, question: str) -> dict:
        question = self._same.get(question, question)
        src = self._source.get(question, "")
        key = (question, src)
        if key not in self._expected:
            pages = self.lib.hybrid(question, self.kq)
            if src and src not in {p["chunk_id"] for p in pages}:
                page = self.lib.get(src)
                pages = pages + ([page] if page else [])

            def widen(q, have):
                ids = {p["chunk_id"] for p in have}
                return [
                    p
                    for p in self.lib.iterative(q, self.kq)
                    if p["chunk_id"] not in ids
                ]

            exp, _ = make_expected(question, pages, self.chat_b, widen=widen)
            self._expected[key] = exp
        return self._expected[key]

    def condition_for(self, question: dict) -> str | None:
        """봇이 되물으면 줄 조건: 모범 답의 갈래 중 하나 (m4 · #173 condition_for)."""
        return pick_condition(
            self.expected(question.get("text") or question.get("question", ""))
        )

    def pages_for(self, question: str, answer: str) -> list[dict]:
        return _dedup(
            self.lib.hybrid(question, self.kq) + self.lib.hybrid(answer or "", self.ka)
        )

    def direct(
        self, question: str, answer: str, pages: list[dict], clarified: str | None
    ) -> dict:
        # 봇 답 · 질문 · 문서가 태그를 닫고 채점 기준인 척하지 못하게 (judge.llm과 같은 울타리, #317)
        user = (
            f"<question>{fence(question)}</question>\n"
            f"<bot_answer>\n{fence_lines(answer) if answer else '(답 없음)'}\n</bot_answer>\n{page_tags(pages)}"
        )
        if clarified:
            user += f'\n<clarification>질문자가 조건을 "{fence(clarified)}"(이)라고 알려 줬습니다.</clarification>'
        v = unfence_all(ask_json(self.chat_a, DIRECT_SYSTEM, user, DIRECT_FMT))
        v["quoteOk"] = bool(v["evidence"]) and any(
            quote_close(v["evidence"], p["text"]) for p in pages
        )
        # 자기모순: 이유에서 '없다'고 한 말이 인용 · 근거 쪽에 그대로 있음 (checks.denied_but_present)
        wrong = denied_but_present(
            v.get("reason", ""), [v.get("evidence", "")] + [p["text"] for p in pages]
        )
        if wrong:
            v["selfContradiction"] = wrong
        return v

    def grade(
        self, question: str, answer: str | None, clarified: str | None = None
    ) -> dict:
        """→ {verdict, cause, a, b, clash, disagree, escalated, pages, evidence}"""
        answer = answer or ""
        exp = self.expected(question)
        pages = self.pages_for(question, answer)
        a = self.direct(question, answer, pages, clarified)
        b, _ = grade_answer(
            question, exp, answer, pages, self.chat_b, clarified_with=clarified
        )
        quotes = [p["quote"] for p in exp.get("points", []) if p.get("verified")]
        clash = direction_clash(answer, quotes)
        a_bad, b_bad = a["verdict"] in BAD, b["verdict"] in BAD
        escalated = False
        if a_bad != b_bad:  # Router: 엇갈릴 때만 근거를 넓혀 A를 한 번 더
            more, _ = self.lib.adaptive(
                question, enough=lambda ps: False, k=max(self.kq, 5)
            )
            wide = _dedup(pages + more)
            if len(wide) > len(pages):
                a = {**self.direct(question, answer, wide, clarified), "first": a}
                escalated = True
        # A 이유가 원문과 스스로 부딪히면(selfContradiction) A의 '틀림' 표는 뺀다 (12/22 E2b P010)
        a_dropped = a["verdict"] in BAD and bool(a.get("selfContradiction"))
        cands = ([] if a_dropped else [a["verdict"]]) + [b["verdict"]]
        cands += ["contradiction"] if clash else []
        final = max(cands, key=lambda x: SEVERITY.get(x, 0))  # Fusion: 가장 무거운 판정
        if (
            final not in BAD
            and "unknown_ok" in cands
            and exp.get("answerable") is False
        ):
            final = "unknown_ok"
        v = {
            "verdict": final,
            "a": a,
            "b": {
                k: b.get(k)
                for k in (
                    "verdict",
                    "missingPoints",
                    "flags",
                    "reason",
                    "coverage",
                    "claims",
                )
            },
            "clash": clash,
            "aDropped": a_dropped,
            "disagree": (a["verdict"] in BAD) != (b["verdict"] in BAD),
            "escalated": escalated,
            "pages": [p["chunk_id"] for p in pages],
            "expected": {
                "answer": exp.get("answer", ""),
                "answerable": exp.get("answerable"),
                **(
                    {"sharedFrom": self._same[question]}
                    if question in self._same
                    else {}
                ),
            },
        }
        v["cause"] = cause_of(v)
        v["evidence"] = (
            a.get("evidence") if a.get("quoteOk") else next(iter(quotes), "")
        )
        if self.table_check:
            tf = [
                {
                    "claim": c.get("text", ""),
                    **check_claim(c.get("text", ""), question, pages),
                }
                for c in (b.get("claims") or [])
            ]
            v["tableChecks"] = [t for t in tf if t["cells"]]
        return v
