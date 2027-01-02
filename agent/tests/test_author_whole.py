"""문서 전체를 보고 출제 (agentic.author_whole). 상품은 지어낸 것, LLM은 가짜."""

import re

import pytest
from agentic import author_whole as W
from agentic import cycle, metrics, report_html
from agentic.runtime import Runtime
from test_agentic import FakeChat

TEXT = {
    1: "제1조 별빛보험의 입원비는 하루 3만원입니다. 다만 입원 4일째부터 지급합니다.",
    2: "제2조 계약일부터 1년 안에 입원하면 입원비의 50%만 지급합니다.",
    3: "제3조 이 보험의 가입 나이는 만 19세부터 60세까지입니다.",
}
PAGES = [
    {"doc_id": "D1", "page": n, "text": t, "chunk_id": f"D1#{n}"}
    for n, t in TEXT.items()
]


def made(question, answer, page, quote, typ="조건 적용", intent="단일 확인", offset=0):
    return {
        "type": typ,
        "question": question,
        "answer": answer,
        "evidence": [{"page": page + offset, "quote": quote, "asked": True}],
        "premise": "",
        "formula": "",
        "intent": intent,
    }


def exam(offset=0):
    return [
        made("제가 사흘 입원했는데 입원비가 나오나요?", "아니요, 입원 4일째부터 지급합니다.", 1, "입원 4일째부터 지급합니다", offset=offset),
        made("가입하고 여섯 달 만에 입원하면 입원비를 다 받나요?", "아니요, 1년 안에 입원하면 50%만 지급합니다.", 2, "1년 안에 입원하면 입원비의 50%만 지급합니다", offset=offset),
        made("만 61세인 아버지도 가입할 수 있나요?", "아니요, 만 60세까지 가입할 수 있습니다.", 3, "없는 인용문입니다 정말로", offset=offset),
    ]  # fmt: skip


def recheck(user):
    qs = re.findall(r"^\d+\. (.+)$", user.split("<questions>")[1], re.M)
    keys = {q["question"]: q["answer"] for q in exam()}
    return {
        "items": [
            {"answer": keys[q], "in_doc": True, "quote": "", "missing_condition": "", "stage_mix": "", "other_answer": "", "common_knowledge": False}
            for q in qs
        ]
    }  # fmt: skip


def chats(questions, seen=None):
    def write(user):
        if seen is not None:
            seen.append(user)
        return {"questions": questions}

    return {
        "open": FakeChat({"open_exam": write}),
        "recheck": FakeChat({"recheck": recheck}),
        "intent": FakeChat({}),
    }


def test_strong_model_sees_every_page_and_bad_quote_is_dropped():
    seen = []
    got = W.write("D1", PAGES, 3, chats(exam(), seen), "- 기본\n  · [감액] 1년 50%")
    assert all(t in seen[0] for t in TEXT.values()) and "[감액] 1년 50%" in seen[0]
    assert "질문 4개" in seen[0]  # 떨어질 것을 생각해 30% 더
    assert [r["disposition"] for r in got].count("사용") == 2
    assert [r["disposition"] for r in got].count("제외") == 1


def test_extra_questions_become_spares():
    got = W.write("D1", PAGES, 1, chats(exam()))
    assert sorted(r["disposition"] for r in got) == ["사용", "예비", "제외"]


def test_false_multi_hop_label_is_fixed_not_dropped():
    q = exam()[0] | {"intent": "다중홉"}
    [r] = W.write("D1", PAGES, 1, chats([q]))
    assert r["disposition"] == "사용" and r["q"]["intent"] == "단일 확인"


def test_across_documents_maps_pages_back_and_reports_coverage():
    other = [{**p, "doc_id": "D2", "chunk_id": f"D2#{p['page']}"} for p in PAGES]
    by_doc = {"D1": PAGES, "D2": other}
    got = cycle.author_whole(by_doc, 3, chats(exam(2 * cycle.LINK_OFFSET)), [])
    ok = [r for r in got if r["disposition"] == "사용"]
    assert [(r["doc"], r["q"]["evidence"][0]["page"]) for r in ok] == [("D2", 1), ("D2", 2)]  # fmt: skip
    cov = cycle.page_coverage(got, PAGES + other)
    assert cov == {"pages": 6, "pagesUsed": 2, "thirds": [0, 1, 1]}
    s, _ = cycle.to_suite(got, "w")
    # 처음부터 고객 말투라 다시 바꾸지 않음 (가짜 LLM에 답이 없어 부르면 실패)
    assert cycle.customer_voice(s, FakeChat({}), FakeChat({})) == 2


def test_long_documents_fall_back_to_topics():
    assert W.fits(PAGES)
    assert not W.fits([{"text": "가" * (W.LIMIT + 1)}])


def test_hints_use_checked_relations_only():
    b = {"base": {"text": "입원비 3만원"}, "modifiers": []}
    assert W.hints([b]) == ""


@pytest.mark.parametrize("n", [0, -1])
def test_nothing_asked_means_no_call(n):
    assert W.write("D1", PAGES, n, {}) == []


def test_trap_type_is_left_to_topic_author():
    assert W.TRAP not in W.OPEN_TYPES and len(W.OPEN_TYPES) == 8


class Stop(Exception):
    pass


@pytest.mark.parametrize("broken", [False, True])
def test_cycle_uses_whole_exam_and_topics_only_for_traps(tmp_path, monkeypatch, broken):
    """시험지가 나올 때까지 실제 순서로: 전체 출제가 되면 주제별 출제는 함정만, 실패하면 전부 주제별로."""
    import json

    def topic(n):
        claim = {"id": f"C{n}", "kind": "조건", "text": TEXT[n], "quote": TEXT[n], "doc": "D1", "page": n}  # fmt: skip
        return {"id": f"T{n}", "title": f"주제{n}", "category": "보장", "statements": [claim]}  # fmt: skip

    wiki = {"topics": [topic(n) for n in TEXT], "links": [], "tables": [], "linted": {}}
    (tmp_path / "wiki.json").write_text(json.dumps(wiki), encoding="utf-8")
    strong = {"recheck": recheck} | (
        {}
        if broken
        else {"open_exam": lambda _: {"questions": exam(cycle.LINK_OFFSET)}}
    )
    rt = Runtime(tmp_path, chat_factory=lambda: FakeChat({}), page_reader=lambda _: PAGES, use_embed=False)  # fmt: skip
    monkeypatch.setattr(rt, "model_chat", lambda *_: FakeChat(strong))
    asked = []

    def topics(rows, *_, **__):
        asked.extend(r["type"] for r in rows)
        q = exam()[0] | {"question": "주제에서 낸 질문인가요?"}
        return [{"ok": True, "disposition": "사용", "doc": "D1", "q": q, "flags": [], "why": ""}]  # fmt: skip

    def stop(*_, **__):
        raise Stop

    monkeypatch.setattr(cycle, "author_topics", topics)
    monkeypatch.setattr(rt, "start", stop)
    with pytest.raises(Stop):
        rt.cycle(
            {"name": "b", "version": "1", "url": "http://127.0.0.1:1"}, "docs", tmp_path / "out",
            wiki_path=tmp_path / "wiki.json", mix={"조건 적용": 2, "문서에 없음": 1},
            rule_n=0, lint_on=False, voice_on=False, log=lambda _: None,
        )  # fmt: skip
    suite = json.loads((tmp_path / "out/suite.json").read_text(encoding="utf-8"))
    assert ("조건 적용" in asked) is broken
    assert sum(q["level"] == "L2" for q in suite["questions"]) == (0 if broken else 2)


@pytest.mark.parametrize("on", [True, False])
def test_cycle_writes_traps_with_the_strong_model(tmp_path, monkeypatch, on):
    """12/30: 전체 출제는 강한 모델인데 함정은 작은 모델이 내고 있었음 (어색한 함정 Q008). 끄면 예전처럼 기본 모델."""
    import json

    text = TEXT[1]
    claim = {"id": "C1", "kind": "조건", "text": text, "quote": text, "doc": "D1", "page": 1}  # fmt: skip
    topic = {"id": "T1", "title": "주제", "category": "보장", "statements": [claim]}
    wiki = {"topics": [topic], "links": [], "tables": [], "linted": {}}
    (tmp_path / "wiki.json").write_text(json.dumps(wiki), encoding="utf-8")
    weak = FakeChat({})
    strong = FakeChat(
        {
            "recheck": recheck,
            "open_exam": lambda _: {"questions": exam(cycle.LINK_OFFSET)},
        }
    )
    rt = Runtime(tmp_path, chat_factory=lambda: weak, page_reader=lambda _: PAGES, use_embed=False)  # fmt: skip
    monkeypatch.setattr(rt, "model_chat", lambda *_: strong)
    used = []

    def author_doc(doc, pages, types, chats, **_):
        used.append((types, {k: c.chat for k, c in chats.items()}))
        return []

    got = []

    def stop(*_, on_result=None, **__):
        on_result({"progress": {"done": 1, "total": 3, "totalFixed": True}})
        raise Stop

    monkeypatch.setattr("agentic.author3.author_doc", author_doc)
    monkeypatch.setattr(rt, "start", stop)
    with pytest.raises(Stop):
        rt.cycle(
            {"name": "b", "version": "1", "url": "http://127.0.0.1:1"}, "docs", tmp_path / "out",
            wiki_path=tmp_path / "wiki.json", mix={"조건 적용": 2, "문서에 없음": 1},
            rule_n=0, lint_on=False, voice_on=False, strong_author=on, on_result=got.append, log=lambda _: None,
        )  # fmt: skip
    assert got[0]["stage"] == "regression" and not got[0]["progress"]["totalFixed"]
    assert [t for t, _ in used] == [["문서에 없음"]]
    for part in ("find", "write", "fix"):
        assert used[0][1][part] is (strong if on else weak)
    assert used[0][1]["recheck"] is strong


def test_report_says_which_pages_the_exam_came_from():
    met = metrics.compute([], {}, {"pages": 6, "pagesUsed": 2, "thirds": [0, 1, 1]})
    assert "문서 6쪽 전체를 보고 출제" in report_html.render(met, [], {})
