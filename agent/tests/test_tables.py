"""표 확인 (agentic.tables). 상품 · 숫자는 전부 지어낸 것."""

from agentic import tables

HEAD = "| 기간 |  | 낸 돈 · (A) | 돌려받는 돈 · (B) |  | 비율 · (B/A) |"


def table(rows):
    lines = [HEAD, "| --- | --- | --- | --- | --- | --- |"]
    return "\n".join(
        lines + [f"| {a} | {b} | {b} | {c} | {c} | {d} |" for a, b, c, d in rows]
    )


MAN = [
    ("6개월", "60,000", "0", "0.0%"),
    ("1년", "120,000", "30,000", "25.0%"),
    ("5년", "600,000", "300,000", "50.0%"),
]
WOMAN = [
    ("6개월", "120,000", "0", "0.0%"),
    ("1년", "240,000", "48,000", "20.0%"),
    ("5년", "1,200,000", "720,000", "60.0%"),
]


def pages(woman=WOMAN):
    top = "■가형\n[ 기준: 30세, 5년만기, 단위-원]\n1. 남자\n< 월 요금> 10,000 원\n"
    return [
        {"doc_id": "T1", "page": 1, "text": top + table(MAN) + "\n※ 예시입니다."},
        {
            "doc_id": "T1",
            "page": 2,
            "text": "2. 여자\n< 월 요금> 20,000 원\n" + table(woman),
        },
    ]


def result(q, a, ps=None):
    return tables.check(q, a, tables.grids(ps or pages()))


def test_grid_unfolds_merged_cells_and_inherits_heading():
    a, b = tables.grids(pages())
    assert [tables._bare(c) for c in b["cols"]] == [
        "기간",
        "낸돈",
        "돌려받는돈",
        "비율",
    ]
    assert b["context"][0] == "■가형" and b["unit"] == "원"
    assert ("여자", "남자") in b["others"][0]["pairs"]
    assert not a["suspect"] and not b["suspect"]


def test_right_cell_passes_even_when_words_differ():
    r = result(
        "30살 딸이 1년 뒤 그만두면 얼마 받아요?", "48,000원이고 비율은 20.0%예요."
    )
    assert [x["result"] for x in r["values"]] == ["맞음", "맞음"]
    r = result(
        "여성이 5년만기로 들고 1년 뒤 그만두면?", "돌려받는 돈은 48,000원입니다."
    )
    assert r["result"] == "맞음"  # '5년만기'는 5년 행을 묻는 게 아님


def test_neighbour_table_row_and_column_are_caught():
    q = "여자가 1년 뒤 그만두면 돌려받는 돈은 얼마예요?"
    for wrong, why in (
        ("30,000원", "남자"),
        ("720,000원", "5년"),
        ("240,000원", "낸돈"),
    ):
        r = result(q, f"{wrong}입니다.")
        assert r["result"] == "다름" and why in r["values"][0]["why"], wrong


def test_value_not_in_table_and_slipped_digit():
    q = "여자가 1년 뒤 그만두면 얼마예요?"
    r = result(q, "돌려받는 돈은 480,000원입니다.")
    assert r["result"] == "다름" and "자릿수" in r["values"][0]["why"]
    assert result(q, "돌려받는 돈은 약 4만 8천원입니다.")["result"] == "맞음"


def test_two_tables_in_one_answer_and_their_difference():
    q = "5년 뒤 그만두면 남자와 여자는 각각 얼마 받고 누가 더 받나요?"
    for a in (
        "남자는 300,000원·50.0%, 여자는 720,000원·60.0%입니다. 여자가 420,000원 더 받아요.",
        "남자와 여자는 각각 300,000원, 720,000원입니다.",
        "300,000원(남자), 720,000원(여자)입니다.",
    ):
        assert result(q, a)["result"] == "맞음", a
    assert result(q, "남자는 720,000원, 여자는 300,000원입니다.")["result"] == "다름"


def test_copied_table_in_source_is_suspect():
    ps = pages(MAN)  # 여자 표에 남자 표 값을 그대로 옮겨 적음
    a, b = tables.grids(ps)
    assert not a["suspect"] and "20,000원" in b["suspect"] and "1쪽" in b["suspect"]
    q = "여자가 1년 뒤 그만두면 돌려받는 돈은 얼마예요?"
    assert result(q, "30,000원입니다.", ps)["result"] == "의심"
    assert result(q.replace("여자", "남자"), "30,000원입니다.", ps)["result"] == "맞음"


def test_ratio_column_is_recomputed():
    ps = pages([WOMAN[0], ("1년", "240,000", "48,000", "35.0%"), WOMAN[2]])
    assert "35.0%" in tables.grids(ps)[1]["suspect"]


def test_unrelated_numbers_stay_silent():
    assert result("상담 수수료는?", "수수료는 30,000원입니다.")["values"] == []
    assert result("몇 년짜리예요?", "5년입니다.")["values"] == []


def test_extra_values_and_formulas_do_not_ring():
    q = "여자가 1년 뒤 그만두면 돌려받는 돈은 얼마예요?"
    for a in (
        "여자는 240,000원 중 48,000원을 돌려받아요.",
        "낸 돈은 20,000원 × 12개월 = 240,000원이고 돌려받는 돈은 48,000원이에요.",
        "남자라면 비율이 25.0%입니다. 여자는 20.0%예요.",
        "돌려받는 돈 30,000원 → 48,000원",
    ):
        assert result(q, a)["result"] == "맞음", a


def test_issue_blocks_wrong_or_untrusted_answer_key():
    q = {"question": "여자가 1년 뒤 그만두면 돌려받는 돈은?", "answer": "30,000원"}
    assert tables.issue(q, pages()).startswith("표 확인: 정답이 표와 다름")
    assert "원본 표" in tables.issue(q, pages(MAN))
    assert tables.issue({**q, "answer": "48,000원"}, pages()) == ""


def test_flag_sends_to_human_but_never_marks_wrong():
    q = "여자가 1년 뒤 그만두면 돌려받는 돈은?"
    ok = {"verdict": "grounded", "decision": "맞음"}
    v = tables.flag(ok, q, "30,000원입니다.", "", pages(), "확인 필요")
    assert v["decision"] == "확인 필요" and v["verdict"] == "grounded"
    assert tables.reasons(v)[0].startswith("봇 답 30,000원: 표와 다름")
    v = tables.flag(ok, q, "48,000원입니다.", "", pages(), "확인 필요")
    assert v["decision"] == "맞음" and tables.reasons(v) == []
    no = {"verdict": "contradiction", "decision": "틀림", "cause": "값 틀림"}
    v = tables.flag(no, q, "30,000원입니다.", "48,000원", pages(), "확인 필요")
    assert v["decision"] == "틀림"  # 이미 틀림이면 그대로
    v = tables.flag(no, q, "모르겠어요.", "30,000원", pages(MAN), "확인 필요")
    assert (
        v["decision"] == "확인 필요" and v["independent"]["verdict"] == "contradiction"
    )


def test_e2e_wrong_cell_goes_to_human_and_report_names_bad_table(fake_bot, tmp_path):
    """봇 호출 → 채점(LLM은 맞다고 함) → 표 확인 → 점수에서 빠짐 → 리포트에 이유와 이상한 원본 표."""
    from agentic import metrics, report_html
    from agentic.rag import Library
    from agentic.review import review_reasons
    from agentic.state import Budget, RunState, Store
    from test_agentic import PAGES, FakeChat, bot_conf, handlers, runner_for

    qs = [
        ("남자가 1년 뒤 그만두면 돌려받는 돈은?", "300,000원이에요."),  # 5년 행 값
        (
            "여자가 1년 뒤 그만두면 돌려받는 돈은?",
            "30,000원이에요.",
        ),  # 원본 표가 남자 표 복사
        ("남자가 5년 뒤 그만두면 돌려받는 돈은?", "300,000원이에요."),
    ]
    suite = {
        "suite_id": "t",
        "questions": [
            {"qid": f"Q{i}", "question": q, "intended": ""}
            for i, (q, _) in enumerate(qs)
        ],
    }
    store = Store(tmp_path / "runs")
    bot = fake_bot([(200, {"answer": a}) for _, a in qs])
    r = runner_for(FakeChat(handlers()), store, [])
    r.bot, r.lib = bot_conf(bot.url), Library(PAGES + pages(MAN))
    st = r.regression(RunState("reg-t", "regression", r.bot, Budget(3, 0, 5.0)), suite)
    got = [i.verdict for i in st.items]
    assert [g["decision"] for g in got] == ["확인 필요", "확인 필요", "맞음"]
    # 같은 답을 다시 채점(regrade)해도 표 확인을 거쳐 같은 결론이어야 함 (#364 리뷰)
    again = r.regrade(store.load("reg-t"), RunState("re", "regrade", r.bot, st.budget))
    assert [i.verdict["decision"] for i in again.items] == [g["decision"] for g in got]
    assert "'5년' 행의 값" in review_reasons(got[0])[-1]
    assert "원본 표가 이상함" in review_reasons(got[1])[-1]

    items = store.load("reg-t")["items"]
    m = metrics.compute(items)
    assert m["counts"]["review"] == 2 and m["counts"]["scored"] == 1
    m["docIssues"] = tables.audit(tables.grids(r.lib.pages))
    html = report_html.render(m, items)
    assert "문서의 표에서 숫자가 안 맞는 곳" in html and "확인할 이유" in html
