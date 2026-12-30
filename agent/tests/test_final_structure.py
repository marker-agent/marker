"""최종 구조(12/28): 위키 · 설계서 · 사이클 조립 · 강건성 · 감사 · 지표 · 리포트. LLM은 가짜.

예시 문서는 지어낸 것 (가상 상해보험: 입원 급여 · 면책 기간 · 표).
"""

from __future__ import annotations

from agentic import audit, cycle, design, metrics, report, report_html, robust, wiki
from test_agentic import FakeChat

P1 = (
    "제3조 입원급여금\n회사는 피보험자가 상해로 입원한 경우 입원 1일당 3만원을 지급합니다.\n"
    "다만, 계약일부터 90일 이내의 입원은 지급하지 않습니다."
)
P2 = "제4조 수술급여금\n| 1종 수술 | 20만원 |\n| 2종 수술 | 50만원 |\n수술은 입원 중일 때만 지급합니다."
P3 = "제5조 청구\n보험금은 청구서를 받은 날부터 3영업일 이내에 지급합니다."
PAGES = [
    {"doc_id": "INS-X1", "page": 1, "text": P1},
    {"doc_id": "INS-X1", "page": 2, "text": P2},
    {"doc_id": "INS-X1", "page": 3, "text": P3},
]


def st(kind, text, quote, page, doc="INS-X1"):
    return {"kind": kind, "text": text, "quote": quote, "page": page, "doc": doc}


TOPICS = {
    "topics": [
        {
            "id": "T001",
            "title": "입원급여금",
            "category": "보장",
            "docs": ["INS-X1"],
            "statements": [
                st(
                    "금액 · 비율",
                    "입원 1일당 3만원",
                    "입원 1일당 3만원을 지급합니다",
                    1,
                ),
                st(
                    "예외",
                    "90일 이내 입원은 지급 안 함",
                    "계약일부터 90일 이내의 입원은 지급하지 않습니다",
                    1,
                ),
            ],
        },
        {
            "id": "T002",
            "title": "수술급여금",
            "category": "보장",
            "docs": ["INS-X1"],
            "statements": [
                st("금액 · 비율", "1종 수술 20만원", "| 1종 수술 | 20만원 |", 2),
                st("금액 · 비율", "2종 수술 50만원", "| 2종 수술 | 50만원 |", 2),
                st("조건", "입원 중일 때만", "수술은 입원 중일 때만 지급합니다", 2),
            ],
        },
        {
            "id": "T003",
            "title": "지급 기한",
            "category": "보험금 청구 · 지급 절차",
            "docs": ["INS-X1"],
            "statements": [
                st("기한 · 기간", "3영업일 이내 지급", "3영업일 이내에 지급합니다", 3)
            ],
        },
    ]
}


# ---------- 위키 ----------


def test_check_statement_quote_and_numbers():
    ok = {
        "kind": "금액 · 비율",
        "text": "입원 1일당 3만원",
        "quote": "입원 1일당 3만원을 지급합니다",
        "page": 9,
    }
    assert wiki.check_statement(ok, PAGES) == ""
    assert ok["page"] == 1  # 찾은 쪽으로 고침
    bad = {"kind": "규칙", "text": "x", "quote": "이런 문장은 없습니다", "page": 1}
    assert wiki.check_statement(bad, PAGES) == "인용이 원문에 없음"
    num = {
        "kind": "금액 · 비율",
        "text": "입원 1일당 7만원",
        "quote": "입원 1일당 3만원을 지급합니다",
        "page": 1,
    }
    assert "숫자" in wiki.check_statement(num, PAGES)


def test_wiki_build_drops_bad_quotes_and_merges(tmp_path):
    def extract(user):
        return {
            "cut_off": False,
            "entries": [
                {
                    "title": "입원급여금",
                    "category": "보장",
                    "statements": [
                        {
                            "kind": "금액 · 비율",
                            "text": "입원 1일당 3만원",
                            "quote": "입원 1일당 3만원을 지급합니다",
                            "page": 1,
                        },
                        {
                            "kind": "규칙",
                            "text": "지어낸 규칙",
                            "quote": "원문에 없는 문장",
                            "page": 1,
                        },
                    ],
                },
                {
                    "title": "수술급여금",
                    "category": "보장",
                    "statements": [
                        {
                            "kind": "조건",
                            "text": "입원 중만",
                            "quote": "수술은 입원 중일 때만 지급합니다",
                            "page": 2,
                        }
                    ],
                },
            ],
        }

    chat = FakeChat(
        {
            "wiki_entries": extract,
            "wiki_groups": lambda u: {
                "groups": [{"title": "급여", "ids": ["E001", "E002"]}]
            },
        }
    )
    w = wiki.build(PAGES, chat, chat, cache_dir=tmp_path, workers=1)
    assert w["stats"]["dropped"] == 1 and w["dropped"][0]["why"] == "인용이 원문에 없음"
    assert [t["title"] for t in w["topics"]] == ["급여"]
    assert len(w["topics"][0]["statements"]) == 2
    wiki.save(w, tmp_path / "w.json")
    assert wiki.load_wiki(tmp_path / "w.json")["topics"][0]["docs"] == ["INS-X1"]


def test_wiki_cache_is_not_reused_when_text_changes(tmp_path):
    read = []

    def extract(user):
        read.append(user)
        return {"cut_off": False, "entries": []}

    chat = FakeChat({"wiki_entries": extract, "wiki_groups": lambda u: {"groups": []}})

    def build(pages):
        wiki.build(pages, chat, chat, cache_dir=tmp_path, workers=1)

    other = [{**p, "doc_id": "INS-X0"} for p in PAGES]
    build(PAGES)
    build(PAGES)
    assert len(read) == 1  # 같은 문서는 다시 안 읽음
    build(other + PAGES)
    assert len(read) == 2  # 문서가 더 들어와도 이미 읽은 문서는 그대로
    build([{**PAGES[0], "text": PAGES[0]["text"] + " 바뀐 문장"}, *PAGES[1:]])
    assert len(read) == 3  # 문서 id · 쪽 범위가 같아도 내용이 바뀌면 다시 읽음


# ---------- 설계서 ----------


def test_design_candidates_and_plan():
    c = design.candidates(TOPICS["topics"][1])
    assert {"표 읽기", "비교", "조건 적용", "계산"} <= set(c)
    p = design.plan(TOPICS, {"표 읽기": 1, "예외 판단": 1, "직접 확인": 2})
    types = [r["type"] for r in p["rows"]]
    assert sorted(types) == ["예외 판단", "직접 확인", "직접 확인", "표 읽기"]
    assert next(r for r in p["rows"] if r["type"] == "표 읽기")["topic"] == "T002"
    assert all(
        sum(r["topic"] == t for r in p["rows"]) <= design.MAX_PER_TOPIC
        for t in ("T001", "T002", "T003")
    )
    assert p["coverage"]["topicsUsed"] == 3


# ---------- 사이클 조립 ----------


def test_window_and_author_topics():
    assert [p["page"] for p in cycle.window(PAGES, [3])] == [2, 3]
    assert [p["page"] for p in cycle.window(PAGES, [99])] == [1, 2, 3]  # 못 찾으면 전체
    rows = design.plan(TOPICS, {"직접 확인": 2})["rows"]
    seen = []

    def run_one(doc, pages, types, focus=""):
        seen.append((doc, [p["page"] for p in pages], types))
        if len(seen) == 2:
            raise ValueError("고장")
        return [{"ok": True, "doc": doc, "q": {"type": types[0]}}]

    got = cycle.author_topics(rows, {"INS-X1": PAGES}, run_one)
    assert (
        len(seen) == 2
        and got[0]["topic"]
        and not got[1]["ok"]
        and "고장" in got[1]["why"]
    )


def _res(typ, question, answer, flip=None, disp="사용"):
    return {
        "ok": disp == "사용",
        "doc": "INS-X1",
        "disposition": disp,
        "topic": "T001",
        "q": {
            "type": typ,
            "question": question,
            "answer": answer,
            "evidence": [
                {"page": 1, "quote": "입원 1일당 3만원", "chunkId": "INS-X1-p1"}
            ],
        },
        "point": {"flip": flip or {}},
    }


def test_to_suite_and_counters():
    rs = [
        _res(
            "조건 적용",
            "계약 100일째 입원하면 하루 얼마 받나요?",
            "하루 3만원입니다.",
            {
                "change": "100일째 → 60일째",
                "after": "지급하지 않습니다.",
                "evidence": [{"quote": "90일 이내"}],
            },
        ),
        _res("문서에 없음", "치과 치료도 주나요?", "문서에 없습니다."),
        _res("직접 확인", "버린 문항", "x", disp="제외"),
        _res(
            "직접 확인", "계약 100일째 입원하면 하루에 얼마 받나요?", "3만원입니다."
        ),  # 겹침 → 뺌
    ]
    s, counters = cycle.to_suite(rs, "c1")
    assert [q["qid"] for q in s["questions"]] == ["Q001", "Q002"]
    assert s["questions"][1]["intended"] == ""  # 함정은 의도한 답 비움
    assert (
        s["questions"][0]["chunk_id"] == "INS-X1-p1"
        and s["questions"][0]["topic"] == "T001"
    )
    assert counters == {
        "Q001": {
            "change": "100일째 → 60일째",
            "after": "지급하지 않습니다.",
            "quote": "90일 이내",
        }
    }
    assert s["hash"] == cycle.suite_hash(s["questions"])
    assert s["skippedDuplicates"][0]["duplicateOf"] == "Q001"
    assert "answer_key" not in s["questions"][0]


def test_passed_and_seeds():
    items = [
        {
            "qid": "Q001",
            "question": "a",
            "verdict": {"verdict": "grounded"},
            "intended": "x",
        },
        {
            "qid": "Q002",
            "question": "b",
            "verdict": {"verdict": "partial"},
            "intended": "y",
        },
        {
            "qid": "Q003",
            "question": "c",
            "verdict": {"verdict": "hallucination"},
            "intended": "",
        },
    ]
    qs = [{"qid": q} for q in ("Q001", "Q002", "Q003")]
    assert cycle.passed(items, qs) == [{"qid": "Q001"}]
    seeds = cycle.seeds_from_wrong(items, 5)
    assert [s["text"] for s in seeds] == [
        "b"
    ]  # 의도한 답이 없는(함정) 문항은 씨앗으로 안 씀


# ---------- 강건성 ----------


def test_robust_build_paraphrase_repeat_multiturn():
    passed = [
        {
            "qid": "Q001",
            "question": "계약 100일째 입원하면 하루 얼마 받나요?",
            "intended": "3만원",
            "chunk_id": "INS-X1-p1",
        },
        {
            "qid": "Q002",
            "question": "1종 수술은 얼마인가요?",
            "intended": "20만원",
            "chunk_id": "INS-X1-p2",
        },
    ]
    counters = {
        "Q001": {
            "change": "100일째 → 60일째",
            "after": "지급하지 않습니다.",
            "quote": "90일 이내",
        }
    }
    chat = FakeChat(
        {
            "paraphrase": lambda u: {
                "questions": [
                    "가입하고 100일 지나 입원했을 때 하루 입원비가 얼마예요?",
                    "1종 수술은 얼마인가요?",
                ]
            },
            "follow_up": lambda u: {
                "items": [
                    {
                        "item": 1,
                        "follow_up": "그럼 100일째가 아니라 60일째면요?",
                        "condition": "계약 60일째예요.",
                        "whole": "계약 60일째 입원하면 하루 얼마 받나요?",
                    }
                ]
            },
        }
    )
    out = robust.build(
        passed, counters, chat, n_paraphrase=2, n_repeat=1, n_multiturn=1
    )
    origins = [q["origin"] for q in out]
    assert origins.count("paraphrase") == 1  # 똑같이 돌아온 둘째는 버림
    assert origins.count("repeat") == 1
    mt = next(q for q in out if q["origin"] == "multiturn")
    solo = next(q for q in out if q["origin"] == "multiturn_solo")
    assert mt["prelude"] == [passed[0]["question"]] and "60일째" in mt["question"]
    assert (
        mt["intended"] == "지급하지 않습니다." and mt["intended_quote"] == "90일 이내"
    )
    assert solo["parent"] == mt["qid"] and solo["question"] == mt["grade_question"]
    assert len({q["qid"] for q in out}) == len(out)


# ---------- 감사 ----------


def _item(
    qid, verdict, origin="suite", skill="직접 확인", intended="3만원", b=None, **kw
):
    return {
        "qid": qid,
        "question": f"질문 {qid}",
        "origin": origin,
        "skill": skill,
        "intended": intended,
        "chunk_id": "INS-X1-p1",
        "verdict": {"verdict": verdict, **(b or {})},
        **kw,
    }


def test_audit_rechecks_wrong_and_sample():
    items = [
        _item("Q001", "contradiction", intended="하루 5만원입니다."),  # 정답지가 틀림
        _item("Q002", "partial", intended="하루 3만원입니다."),  # 정답지 맞음
        _item("Q003", "grounded", intended="하루 3만원입니다."),
        _item("Q004", "grounded", intended="하루 3만원입니다.", error="timeout"),
    ]

    def recheck(user):
        n = user.count("\n", user.index("<questions>")) - 1
        return {
            "items": [
                {
                    "answer": "하루 3만원입니다.",
                    "in_doc": True,
                    "quote": "입원 1일당 3만원을 지급합니다",
                    "missing_condition": "",
                    "stage_mix": "",
                    "other_answer": "",
                    "common_knowledge": False,
                }
            ]
            * n
        }

    chat = FakeChat({"recheck": recheck})
    au = audit.run(items, PAGES, chat, sample_ok=1)
    assert set(au["invalid"]) == {"Q001"}
    assert {r["qid"] for r in au["checked"]} == {
        "Q001",
        "Q002",
        "Q003",
    }  # 봇 오류 문항은 안 봄
    assert au["okSample"] == {"checked": 1, "invalid": 0}
    assert len(chat.calls) == 1  # 문서마다 한 번


# ---------- 지표 ----------


def _b(coverage, claims, missing=()):
    return {
        "b": {
            "coverage": coverage,
            "claims": [{"status": s, "text": "t", "quote": "q"} for s in claims],
            "missingPoints": list(missing),
        }
    }


def test_metrics_accuracy_audit_and_groundedness():
    items = [
        _item(
            "Q001",
            "grounded",
            b=_b(["covered", "covered"], ["supported", "matches_point"]),
        ),
        _item(
            "Q002",
            "partial",
            b=_b(["covered", "missing"], ["supported"], ["다만 90일 이내 제외"]),
        ),
        _item("Q003", "contradiction", intended="5만원"),  # 감사에서 무효
        _item("Q004", "unknown_ok", skill="문서에 없음", intended=""),
        _item("Q005", "missed", answer="모르겠습니다"),  # 주장 없음 → 근거 N/A
    ]
    m = metrics.compute(items, {"Q003": "다시 풀기와 다름"})
    acc = m["accuracy"]
    assert acc["overall"]["k"] == 2 and acc["overall"]["n"] == 4
    assert acc["beforeAudit"]["n"] == 5  # 감사 전 점수도 같이
    assert acc["completeness"] == round((1 + 0.5) / 2, 3)
    assert acc["abstention"]["correctAbstention"]["rate"] == 1.0
    assert acc["abstention"]["falseRefusal"]["k"] == 1
    g = m["groundedness"]
    assert (
        g["claims"]["total"] == 3
        and g["measurable"]["k"] == 2
        and g["measurable"]["n"] == 4
    )
    codes = m["errorCodes"]
    assert codes["MISSING_EXCEPTION"]["items"] == ["Q002"]
    assert codes["INVALID_TEST_CASE"]["items"] == ["Q003"]
    assert codes["FALSE_REFUSAL"]["items"] == ["Q005"]
    assert m["counts"]["invalid"] == 1 and m["questionQuality"]["invalidRate"]["k"] == 1
    assert m["byType"]["문서에 없음"]["k"] == 1


def test_metrics_partial_with_contradicted_claim_is_factual():
    it = _item("Q001", "partial", b=_b(["covered", "missing"], ["contradicts_doc"]))
    assert metrics.error_code(it) == "FACTUAL_ERROR"


def test_metrics_robustness_and_context_loss():
    items = [
        _item("Q001", "grounded"),
        _item("Q002", "grounded"),
        _item("R001", "grounded", origin="paraphrase", parent="Q001"),
        _item("R002", "partial", origin="paraphrase", parent="Q002"),
        _item("R003", "grounded", origin="repeat", parent="Q001"),
        # 멀티턴: 이어서 물으면 틀리고 한 번에 물으면 맞음 → 맥락 놓침
        _item("R004", "contradiction", origin="multiturn", parent="Q001"),
        _item("R005", "grounded", origin="multiturn_solo", parent="R004"),
        # 멀티턴: 한 번에 물어도 틀림 → 맥락 놓침 아님
        _item("R006", "contradiction", origin="multiturn", parent="Q002"),
        _item("R007", "contradiction", origin="multiturn_solo", parent="R006"),
        _item("P001", "partial", origin="boundary"),
    ]
    m = metrics.compute(items)
    rb = m["robustness"]
    assert rb["paraphrase"]["k"] == 1 and rb["paraphrase"]["brokeOnRephrase"] == [
        "R002"
    ]
    assert rb["repeat"]["k"] == 1
    assert rb["multiturn"]["n"] == 2 and rb["multiturn"]["contextLoss"] == ["R004"]
    assert m["errorCodes"]["CONTEXT_LOSS"]["items"] == ["R004"]
    assert "R006" in m["errorCodes"]["FACTUAL_ERROR"]["items"]
    assert m["accuracy"]["overall"]["n"] == 2  # 강건성 · 탐색은 본 점수에 안 섞음
    assert m["counts"]["explore"] == 1


def test_wilson_bounds():
    assert metrics.wilson(0, 0) is None
    lo, hi = metrics.wilson(10, 10)
    assert 0.6 < lo < 1.0 and hi == 1.0


# ---------- 리포트 ----------


def test_report_html_renders_escaped():
    items = [
        _item(
            "Q001", "grounded", answer="하루 3만원", b=_b(["covered"], ["supported"])
        ),
        _item(
            "Q002",
            "contradiction",
            answer="<script>x</script>",
            intended_quote="입원 1일당 3만원",
        ),
        _item(
            "R001", "grounded", origin="multiturn", parent="Q001", prelude=["앞 질문"]
        ),
    ]
    m = metrics.compute(
        items, {}, {"topics": 3, "topicsUsed": 2, "categories": 2, "categoriesUsed": 1}
    )
    h = report_html.render(m, items, {"봇": "test-bot"}, {})
    assert "MARKER 검증 리포트" in h and "test-bot" in h
    assert "<script>x</script>" not in h and "&lt;script&gt;" in h
    assert "사실 오류" in h and "앞 턴" in h and "위키 주제 3개 중 2개" in h


def test_load_wiki_normalizes_short_kinds(tmp_path):
    import json

    raw = [
        {
            "id": "T001",
            "title": "t",
            "category": "보장",
            "statements": [st("금액", "a", "b", 1), st("기간", "c", "d", 1)],
        }
    ]
    (tmp_path / "i.json").write_text(
        json.dumps(raw, ensure_ascii=False), encoding="utf-8"
    )
    w = wiki.load_wiki(tmp_path / "i.json")
    assert [s["kind"] for s in w["topics"][0]["statements"]] == [
        "금액 · 비율",
        "기한 · 기간",
    ]
    assert wiki.norm_kind("이상한 종류") == "규칙"


def test_turn2_only_simple_changes():
    assert (
        robust._turn2("가입 후 8개월 → 1년 2개월") == "그럼 1년 2개월이면 어떻게 돼요?"
    )
    assert robust._turn2("기산일인 '해지된 날부터'를 3년이 지난 시점으로 바꿈") == ""
    assert robust._turn2("성별을 남자 → 여자(또는 여자 → 남자)로 바꾼다.") == ""
    assert (
        robust._turn2("만65세 이상 → 만64세", "만64세 계약자는 철회할 수 있나요?") == ""
    )


def test_repeat_values_superset_is_consistent():
    items = [
        _item("Q001", "grounded", answer="15일 이내면 철회할 수 있어요."),
        _item(
            "R001",
            "grounded",
            origin="repeat",
            parent="Q001",
            answer="15일 이내면 돼요. 보험기간 90일 이내 계약은 제외.",
        ),
        _item("Q002", "grounded", answer="하루 3만원입니다."),
        _item(
            "R002",
            "grounded",
            origin="repeat",
            parent="Q002",
            answer="하루 5만원입니다.",
        ),
    ]
    rep = metrics.compute(items)["robustness"]["repeat"]
    assert rep["k"] == 1 and rep["valuesChanged"] == ["R002"]


# ---------- 위키 점검 ----------


def _lint_wiki():
    import copy

    return copy.deepcopy(TOPICS)


def test_lint_code_checks_uncovered_and_pairs():
    from agentic import wiki_lint as L

    w = _lint_wiki()
    w["topics"][2]["statements"].append(
        st("규칙", "x", "1종 수술 | 20만원", 2)
    )  # T002와 같은 인용 (기호만 다름)
    w["topics"][0]["statements"].append(st("규칙", "지어냄", "없는 인용 문장입니다", 1))
    iss = L.code_checks(w, PAGES)
    assert sorted(x["check"] for x in iss) == ["duplicate", "quote"]
    pages = PAGES + [{"doc_id": "INS-X1", "page": 4, "text": "가" * 400}]
    assert [p["page"] for p in L.uncovered(w, pages)] == [4]
    # 같은 주제 · 금액 · 다른 쪽 · 숫자 다름 → 후보
    w["topics"][1]["statements"].append(
        st("금액 · 비율", "1종 수술 30만원", "1종 수술 30만원", 3)
    )
    assert L.conflict_pairs(w)


def test_lint_faith_and_conflict_with_fake_llm():
    from agentic import wiki_lint as L

    w = _lint_wiki()
    chat = FakeChat(
        {
            "wiki_faith": lambda u: {"bad": [{"n": 2, "why": "뜻 뒤집힘"}]},
            "wiki_conflict": lambda u: {
                "items": [
                    {"n": 1, "same_case": True, "conflict": True, "why": "금액 다름"}
                ]
            },
        }
    )
    got = L.faith_checks(w, chat)
    assert got == [{"topic": "T001", "n": 1, "check": "faith", "why": "뜻 뒤집힘"}]
    pairs = [(("T002", 0), ("T002", 1))]
    c = L.judge_conflicts(w, pairs, chat)
    assert c[0]["why"] == "금액 다름" and c[0]["a"]["page"] == 2


def test_lint_mutate_and_self_test():
    from agentic import wiki_lint as L

    w = _lint_wiki()
    w2, truth = L.mutate(w, 4, seed=1)
    assert len(truth) >= 3 and w2 != w and w == _lint_wiki()  # 원본은 그대로
    hows = {x["how"] for x in truth}
    assert "fake_quote" in hows

    # 가짜 LLM: 뜻 뒤집힘 · 예외 빠짐만 잡는다고 가정
    def faith(user):
        import json as _j

        claims = _j.loads(user.split("<claims>\n")[1].split("\n</claims>")[0])
        return {
            "bad": [
                {"n": c["n"], "why": "다름"}
                for c in claims
                if "예외 없음" in c["text"] or "이후" in c["text"]
            ]
        }

    r = L.self_test(w, PAGES, FakeChat({"wiki_faith": faith}), n=4, seed=1)
    assert (
        r["mutated"] == len(truth)
        and r["byKind"]["fake_quote"]["byCode"] == r["byKind"]["fake_quote"]["n"]
    )
    assert 0 <= r["falseAlarm"] <= r["clean"]


def test_lint_run_marks_and_design_skips():
    from agentic import wiki_lint as L

    chat = FakeChat(
        {
            "wiki_faith": lambda u: {"bad": [{"n": 1, "why": "숫자 다름"}]},
            "wiki_conflict": lambda u: {"items": []},
        }
    )
    got = L.run(_lint_wiki(), PAGES, chat, self_test_n=0)
    marked = [
        s for t in got["wiki"]["topics"] for s in t["statements"] if s.get("lint")
    ]
    assert len(marked) == 1 and marked[0]["lint"].startswith("faith")
    assert got["report"]["issues"]["faith"] == 1
    # 표시된 주장은 설계서 후보에서 빠짐
    p = design.plan(got["wiki"], {"직접 확인": 3})
    used = {(r["topic"]) for r in p["rows"]}
    assert used  # 다른 주장이 남아 있으면 주제는 계속 쓰임


# ---------- 약한 부분 추가 질문 ----------


def test_followup_signals_pick_codes_and_skip_invalid():
    from agentic import followup

    items = [
        _item("Q001", "grounded"),
        _item("Q002", "partial", skill="예외 판단", chunk_id="INS-X1-p1"),  # 예외 누락
        _item("Q003", "contradiction", chunk_id="INS-X1-p1"),  # 같은 쪽 → 한 번만
        _item("Q004", "contradiction", chunk_id="INS-X1-p3"),  # 감사 무효
        _item(
            "R001",
            "contradiction",
            origin="paraphrase",
            parent="Q001",
            chunk_id="INS-X1-p2",
        ),
        _item("Q005", "missed", chunk_id=""),  # 근거 쪽 없음 → 못 씀
    ]
    sigs = followup.signals(items, {"Q004": "정답 틀림"}, limit=5)
    assert [(s["qid"], s["code"], s["page"]) for s in sigs] == [
        ("Q002", "MISSING_EXCEPTION", 1),
        ("R001", "FACTUAL_ERROR", 2),
    ]


def test_followup_make_uses_strategy_types_and_dedupes():
    from agentic import followup

    seen = []

    def run_one(doc, pages, types, focus=""):
        seen.append(([p["page"] for p in pages], types, focus))
        return [
            {
                "disposition": "사용",
                "doc": doc,
                "q": {
                    "type": types[0],
                    "question": "계약 60일째 입원하면 입원급여금을 받나요?",
                    "answer": "받지 못합니다.",
                    "evidence": [{"quote": "90일 이내", "chunkId": "INS-X1-p1"}],
                },
            },
            {
                "disposition": "사용",
                "doc": doc,
                "q": {
                    "type": types[1],
                    "question": "이미 물은 질문입니다",
                    "answer": "x",
                    "evidence": [],
                },
            },
            {
                "disposition": "제외",
                "doc": doc,
                "q": {
                    "type": types[0],
                    "question": "버림",
                    "answer": "",
                    "evidence": [],
                },
            },
        ]

    sigs = [
        {
            "qid": "Q002",
            "code": "MISSING_EXCEPTION",
            "doc": "INS-X1",
            "page": 1,
            "skill": "예외 판단",
        }
    ]
    qs, log = followup.make(
        sigs, {"INS-X1": PAGES}, run_one, ["이미 물은 질문입니다"], 1
    )
    assert seen[0][:2] == ([1, 2], ["예외 판단", "조건 적용"])
    assert "정답 근거 원문" in seen[0][2]  # 틀린 질문 · 정답 근거를 초점으로 넘김
    assert (
        [q["qid"] for q in qs] == ["F1-01"]
        and qs[0]["parent"] == "Q002"
        and qs[0]["origin"] == "followup"
    )
    assert log[0]["used"] == 1 and len(log[0]["skipped"]) == 1


def test_followup_focus_carries_the_real_miss_and_drops_unrelated_questions():
    """12/30: 신호에 틀린 질문 · 정답 · 근거가 빠져 초점이 빈칸으로 나갔고, 옆 조항 질문이 그대로 쓰였음."""
    from agentic import followup

    miss = _item(
        "Q012",
        "contradiction",
        intended="90일이 되는 날의 다음날부터 보장합니다.",
        intended_quote="보험계약일부터 90일이 되는 날의 다음날을 임플란트보장개시일로 합니다",
        answer="계약한 날부터 바로 보장됩니다.",
    )
    miss["question"] = "임플란트 치료비는 가입하고 언제부터 보장되나요?"
    sigs = followup.signals([miss])
    focuses = []

    def q(question, quote):
        return {
            "disposition": "사용",
            "doc": "INS-X1",
            "q": {
                "type": "직접 확인",
                "question": question,
                "answer": "답",
                "evidence": [{"quote": quote, "chunkId": "INS-X1-p1"}],
            },
        }

    def run_one(doc, pages, types, focus=""):
        focuses.append(focus)
        return [
            q(
                "가입 80일째 이를 뽑고 심으면 돈이 나오나요?",
                "90일이 되는 날의 다음날을 임플란트보장개시일로",
            ),
            q(
                "보험료 자동대출납입은 몇 회까지 되나요?",
                "자동대출납입기간은 1년을 한도로 하며 재신청하여야 합니다",
            ),
        ]

    qs, log = followup.make(sigs, {"INS-X1": PAGES}, run_one, [], 1)
    for text in (
        miss["question"],
        miss["answer"],
        miss["intended"],
        miss["intended_quote"],
    ):
        assert text in focuses[0]
    assert [x["question"][:6] for x in qs] == ["가입 80일"]
    assert len(log[0]["offtopic"]) == 1 and "자동대출납입" in log[0]["offtopic"][0]


def test_followup_summary_and_metrics_keep_main_separate():
    from agentic import followup

    items = [
        _item("Q001", "partial", skill="예외 판단"),
        _item("F1-01", "contradiction", origin="followup", parent="Q001"),
        _item("F1-02", "grounded", origin="followup", parent="Q001"),
    ]
    logs = [
        [
            {
                "signal": "Q001",
                "code": "MISSING_EXCEPTION",
                "strategy": "s",
                "types": ["예외 판단"],
                "used": 2,
            }
        ]
    ]
    s = followup.summary(items, logs)
    assert (
        s["asked"] == 2
        and s["rounds"][0]["wrong"] == 1
        and s["rounds"][0]["found"][0]["qid"] == "F1-01"
    )
    m = metrics.compute(items)
    assert m["accuracy"]["overall"]["n"] == 1 and m["counts"]["followup"] == 2
    assert "F1-01" in m["errorCodes"]["FACTUAL_ERROR"]["items"]
    m["followup"] = s
    m["wikiLint"] = {
        "statements": 10,
        "flagged": 1,
        "faith": 1,
        "quote": 0,
        "reextractedPages": 2,
        "conflicts": [],
    }
    h = report_html.render(m, items, {}, {})
    assert "약한 부분 추가 질문" in h and "1바퀴" in h and "위키 점검" in h


# ---------- 출제자 초점 ----------


def test_topic_focus_lists_unflagged_claims_of_doc():
    t = {**TOPICS["topics"][1]}
    t["statements"] = t["statements"] + [
        {**st("규칙", "표시된 주장", "q", 2), "lint": "faith: x"}
    ]
    f = cycle.topic_focus(t, "INS-X1")
    assert "수술급여금" in f and "1종 수술 20만원" in f and "표시된 주장" not in f


def test_author_topics_passes_focus_only_with_wiki():
    rows = design.plan(TOPICS, {"직접 확인": 1})["rows"]
    got = []
    cycle.author_topics(
        rows, {"INS-X1": PAGES}, lambda d, p, t, f="": got.append(f) or [], wiki=TOPICS
    )
    cycle.author_topics(
        rows, {"INS-X1": PAGES}, lambda d, p, t, f="": got.append(f) or []
    )
    assert got[0].startswith("위키 주제:") and got[1] == ""


def test_author_doc_uses_focus_prompt_only_with_focus():
    from agentic import author3

    calls = []

    def find(user):
        calls.append(user)
        return {"points": []}

    chat = FakeChat({"points": find})
    chats = {"find": chat, "write": chat, "fix": chat, "recheck": chat}
    author3.author_doc("INS-X1", PAGES, ["직접 확인"], chats)
    author3.author_doc(
        "INS-X1", PAGES, ["직접 확인"], chats, focus="위키 주제: 입원급여금"
    )
    sys_prompts = [m[0]["content"] for _, m in chat.calls]
    assert sys_prompts[0] == author3.FIND and sys_prompts[1] == author3.FIND_FOCUS
    assert "<focus>" not in calls[0] and "<focus>\n위키 주제: 입원급여금" in calls[1]


# ---------- 표는 코드가 행째로 (12/29: LLM이 표의 행을 건너뜀) ----------

TABLE_PAGES = [
    {
        "doc_id": "INS-X2",
        "page": 1,
        "text": "(별표2)\n대상 분류표\n[표] 다음에 적은 것을 말합니다\n"
        "| 분류항목 | 분류코드 |\n| --- | --- |\n| 가 항목 | C00 |\n| 나 항목 | C15 |\n",
    },
    {
        "doc_id": "INS-X2",
        "page": 2,
        "text": "[표]\n| 분류항목 | 분류코드 |\n| --- | --- |\n| 만성 항목 | D47.1 |\n"
        "제3조(다른 것의 정의)\n| 구분 | 금액 |\n| --- | --- |\n| 진단 | 100만원 |\n",
    },
]


def test_wiki_tables_keep_every_row_with_section():
    ts = wiki.tables(TABLE_PAGES)
    assert [(t["page"], len(t["rows"])) for t in ts] == [(1, 2), (2, 1), (2, 1)]
    assert ts[0]["section"] == "(별표2) 대상 분류표"
    assert ts[1]["section"] == "(별표2) 대상 분류표"  # 다음 쪽으로 이어진 표
    assert ts[2]["section"] == "제3조(다른 것의 정의)"
    cov = wiki.coverage({"topics": [], "tables": ts}, TABLE_PAGES)
    assert cov["tableRows"] == cov["tableRowsKept"]
    assert cov["codes"] == 3 and cov["codesMissing"] == []
    # 표가 없는 옛 위키: 코드가 표에 있어도 빠진 것으로 셈
    old = wiki.coverage({"topics": [], "tables": []}, TABLE_PAGES)
    assert old["codesMissing"] == ["C00", "C15", "D47.1"] and old["tableRowsKept"] == 0


def test_tables_reach_design_and_author_focus():
    topic = {
        "id": "T001",
        "title": "분류",
        "category": "질병 · 용어 정의",
        "statements": [
            {
                "kind": "규칙",
                "text": "분류를 따른다",
                "quote": "q",
                "page": 2,
                "doc": "INS-X2",
            }
        ],
    }
    w = {"topics": [topic], "tables": wiki.tables(TABLE_PAGES)}
    assert [r["type"] for r in design.plan(w, {"표 읽기": 1})["rows"]] == ["표 읽기"]
    focus = cycle.topic_focus(topic, "INS-X2", w["tables"])
    assert "D47.1" in focus and "대상 분류표" in focus
    assert "C00" not in focus  # 주제에 없는 쪽의 표는 안 넘김


# ---------- 문서 간 관계 (12/29 하윤: 문서별 관계까지) ----------

LINK_PAGES = [
    {
        "doc_id": "INS-A",
        "page": 1,
        "text": "만성 골수증식질환 D47.1은 암 분류표에 있는 질병입니다.",
    },
    {"doc_id": "INS-A", "page": 2, "text": "분류표 다음 쪽. D47.1 참고"},
    {
        "doc_id": "INS-B",
        "page": 5,
        "text": "경계성종양에서 D47.1은 제외합니다. 다만 다른 담보는 따로 봅니다.",
    },
]


def test_links_join_other_documents_not_neighbor_pages():
    got = wiki.links(LINK_PAGES)
    one = next(x for x in got if x["name"] == "D47.1")
    assert one["cross"] and {one["a"]["doc"], one["b"]["doc"]} == {"INS-A", "INS-B"}
    assert wiki.links(LINK_PAGES[:2]) == []  # 바로 붙은 쪽끼리는 '흩어진 두 곳'이 아님
    assert wiki.add_structure({"topics": []}, LINK_PAGES)["links"] == got


def test_author_links_shows_both_documents_and_maps_pages_back():
    by_doc = {"INS-A": LINK_PAGES[:2], "INS-B": LINK_PAGES[2:]}
    seen = {}

    def run_one(doc, ps, types, focus):
        seen.update(pages=[p["page"] for p in ps], types=types, focus=focus, text=ps)
        ev = [
            {"page": p["page"], "quote": "D47.1", "chunkId": p["chunk_id"]}
            for p in (ps[0], ps[-1])
        ]
        return [
            {
                "ok": True,
                "doc": doc,
                "disposition": "사용",
                "point": {"evidence": []},
                "q": {"evidence": ev},
            }
        ]

    [r] = cycle.author_links(wiki.links(LINK_PAGES), by_doc, run_one, limit=1)
    assert len(set(seen["pages"])) == len(seen["pages"]) and seen["types"] == [
        "근거 연결"
    ]
    assert "D47.1" in seen["focus"] and "(문서: INS-B)" in seen["text"][-1]["text"]
    assert {(e["doc"], e["page"]) for e in r["q"]["evidence"]} <= {
        ("INS-A", 1),
        ("INS-A", 2),
        ("INS-B", 5),
    }
    assert {e["doc"] for e in r["q"]["evidence"]} == {"INS-A", "INS-B"}
    assert r["doc"] == "INS-A" and r["topicTitle"] == "D47.1"


def test_links_skip_copied_text():
    same = (
        "이 계약에서 초기유방암이라 함은 C50에 해당하는 질병 중 침윤암종의 크기가 2센티미터 이하이면서 "
        "림프절 전이나 타 장기 전이가 없는 상태의 질병을 말합니다. 다만 남성은 제외합니다."
    )
    pages = [
        {"doc_id": "INS-A", "page": 1, "text": "요약 안내. " + same},
        {"doc_id": "INS-B", "page": 7, "text": "제5조 정의. " + same},
    ]
    assert wiki.links(pages) == []  # 옮겨 적은 곳은 한쪽만 읽으면 되니 다중홉이 아님


# ---------- 12/29: 문서 간 문항의 감사 · '확인 필요' 집계 ----------


def test_audit_shows_every_evidence_document():
    pages = PAGES + [
        {
            "doc_id": "INS-Y1",
            "page": 4,
            "text": "제9조 특약은 하루 2만원을 더 지급합니다.",
        }
    ]
    item = _item("Q001", "contradiction", intended="하루 5만원입니다.")
    item["chunk_ids"] = ["INS-X1-p1", "INS-Y1-p4"]
    seen = []

    def recheck(user):
        seen.append(user)
        return {"items": []}

    audit.run([item], pages, FakeChat({"recheck": recheck}), sample_ok=0)
    assert '<document id="INS-X1">' in seen[0] and '<document id="INS-Y1">' in seen[0]


def test_suite_and_robust_keep_every_evidence_chunk():
    r = _res("근거 연결", "특약까지 하루 얼마 받나요?", "하루 5만원입니다.")
    r["q"]["evidence"] = [
        {"quote": "3만원", "chunkId": "INS-X1-p1"},
        {"quote": "2만원", "chunkId": "INS-Y1-p4"},
    ]
    s, _ = cycle.to_suite([r], "c2")
    assert s["questions"][0]["chunk_ids"] == ["INS-X1-p1", "INS-Y1-p4"]
    rs = robust.build(s["questions"], {}, None, 0, 1, 0)
    assert rs[0]["chunk_ids"] == ["INS-X1-p1", "INS-Y1-p4"]


def test_review_is_neither_correct_nor_wrong():
    review = {"decision": "확인 필요"}
    items = [
        _item("Q001", "grounded", b={"decision": "맞음"}),
        _item("Q002", "grounded", b=review),
        _item("Q003", "contradiction", b={"decision": "틀림"}),
        _item("R001", "grounded", origin="repeat", parent="Q002"),
    ]
    m = metrics.compute(items)
    assert m["accuracy"]["overall"]["k"] == 1 and m["accuracy"]["overall"]["n"] == 2
    assert m["accuracy"]["beforeAudit"]["n"] == 2
    assert m["review"] == {"count": 1, "items": ["Q002"]}
    assert m["counts"]["scored"] == 2 and m["counts"]["review"] == 1
    assert (
        m["robustness"]["repeat"]["n"] == 0
    )  # 기준 문항이 확실하지 않으면 강건성도 안 셈
    assert cycle.passed(items, [{"qid": "Q001"}, {"qid": "Q002"}]) == [{"qid": "Q001"}]
    h = report_html.render(m, items, {}, {})
    assert "확인 필요 1개" in h and "<span class='verdict warn'>확인 필요</span>" in h


def test_robust_build_drops_paraphrase_that_changes_the_question():
    # 자체 테스트 R002: 바꿔 말하며 '보존치료'가 빠져 질문이 모호해졌는데 봇 약점으로 셈
    passed = [
        {
            "qid": "Q001",
            "question": "보존치료를 받으면 얼마를 받나요?",
            "intended": "3만원",
        },
        {"qid": "Q002", "question": "1종 수술은 얼마인가요?", "intended": "20만원"},
    ]
    chat = FakeChat(
        {
            "paraphrase": lambda u: {
                "questions": [
                    "가입하고 치료받으러 가면 돈이 얼마나 나와요?",
                    "제가 받은 게 일종 수술이라던데 보험금 얼마 들어와요?",
                ]
            }
        }
    )
    check = FakeChat(
        {
            "same_question": lambda u: {
                "items": [
                    {"item": 1, "same": False, "lost": "보존치료"},
                    {"item": 2, "same": True, "lost": ""},
                ]
            }
        }
    )
    dropped = []
    out = robust.build(passed, {}, chat, 2, 0, 0, chat_check=check, dropped=dropped)
    assert [q["parent"] for q in out] == ["Q002"]
    assert dropped[0]["qid"] == "Q001" and "보존치료" in dropped[0]["why"]
    assert "보존치료를 받으면" in check.calls[0][1][-1]["content"]

    # 확인 답이 없으면 쓰지 않음 (확인 안 된 질문으로 약점을 만들지 않게)
    silent = FakeChat({"same_question": lambda u: {"items": []}})
    assert robust.build(passed, {}, chat, 2, 0, 0, chat_check=silent) == []


def test_compare_marks_a_new_wrong_value_among_kept_wrong():
    # 자체 테스트 Q005: '확인할 수 없다' → 남자 금액을 여자 것으로 지어냄. 둘 다 틀림이라 '그대로'로만 보였음
    def state(run_id, claim, status):
        verdict = {
            "verdict": "contradiction",
            "b": {"claims": [{"text": claim, "status": status}]},
        }
        item = {"qid": "Q005", "question": "5년 시점 환급금은?", "verdict": verdict}
        return {"run_id": run_id, "suite_hash": "h", "items": [item]}

    before = state("a", "5년 시점 여자 금액은 확인할 수 없습니다.", "contradicts_doc")
    after = state("b", "여자도 554,914원입니다.", "contradicts_point")
    got = report.compare(before, after)
    assert got["kept"] == ["Q005"] and got["newWrongValue"] == ["Q005"]
    assert report.compare(after, before)["newWrongValue"] == []


def test_robust_build_retries_a_changed_paraphrase_once_with_what_was_lost():
    passed = [
        {
            "qid": "Q001",
            "question": "보존치료를 받으면 얼마를 받나요?",
            "intended": "3만원",
        }
    ]
    said = {
        False: "가입하고 치료받으러 가면 돈이 얼마나 나와요?",
        True: "충치 때운 것 같은 보존치료 하면 보험에서 얼마 줘요?",
    }
    chat = FakeChat(
        {"paraphrase": lambda u: {"questions": [said["꼭 남길 것: 보존치료" in u]]}}
    )
    check = FakeChat(
        {
            "same_question": lambda u: {
                "items": [
                    {
                        "item": 1,
                        "same": "보존치료 하면" in u,
                        "lost": "" if "보존치료 하면" in u else "보존치료",
                    }
                ]
            }
        }
    )
    dropped = []
    out = robust.build(passed, {}, chat, 1, 0, 0, chat_check=check, dropped=dropped)
    assert [q["question"] for q in out] == [said[True]] and dropped == []
    assert len(chat.calls) == 2 and len(check.calls) == 2


def test_explore_count_does_not_include_the_starting_questions():
    import inspect

    from agentic.agent import Runner

    made = inspect.signature(Runner.seed_from_docs).parameters["n"].default
    assert cycle.explore_total(5, []) == made + 5  # 틀린 문항이 없으면 문서에서 만듦
    assert cycle.explore_total(5, [{"id": "S001"}]) == 6
