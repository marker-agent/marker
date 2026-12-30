"""표준약관과 다른 곳 찾기 (agentic.standard). 표준 · 상품 글은 모두 지어낸 것."""

import pytest
from agentic import author_whole, standard

NAMES = ["청약의 철회", "계약의 무효", "보험계약대출", "배당금의 지급", "주소변경통지", "대표자의 지정",
         "계약의 소멸", "소멸시효", "분쟁의 조정", "개인정보보호", "보험나이", "해약환급금"]  # fmt: skip
STD = {
    "청약의 철회": "계약자는 증권을 받은 날부터 15일 이내에 청약을 철회할 수 있습니다.",
    "보험계약대출": "① 계약자는 해약환급금 범위에서 회사가 정한 방법에 따라 대출을 받을 수 있습니다.",
    "소멸시효": "보험금 청구권은 3년간 행사하지 않으면 소멸시효가 완성됩니다.",
    "주소변경통지": "이사한 고객은 새 주소와 연락처를 지체 없이 콜센터에 알려야 합니다.",
}


def doc(texts, names=NAMES, doc_id="D1"):
    body = "\n".join(
        f"제{i}조({n}) {texts.get(n, f'회사와 계약자는 {n} 사항을 약관에서 정한 대로 따릅니다.')}"
        for i, n in enumerate(names, 1)
    )
    half = body.index("제7조")  # 두 쪽에 걸친 문서
    return [
        {"doc_id": doc_id, "page": 1, "text": body[:half]},
        {"doc_id": doc_id, "page": 2, "text": body[half:]},
    ]


def std():
    pages = doc(STD)
    pages[0]["text"] = "목차\n□별빛보험<개정 2020.1.1.>\n" + pages[0]["text"]
    return standard.parse(pages)


def test_parse_splits_the_annex_into_kinds():
    got = std()
    assert list(got) == ["별빛보험"] and len(got["별빛보험"]) == 12


def test_same_text_gives_no_hint():
    assert standard.compare(std(), doc(STD)) == []


def test_reversed_number_added_and_missing_are_found():
    mine = STD | {
        "보험계약대출": "이 계약은 보험계약대출을 운용하지 않습니다.",
        "청약의 철회": "계약자는 증권을 받은 날부터 20일 이내에 청약을 철회할 수 있습니다.",
        "소멸시효": STD["소멸시효"] + " 다만, 갱신한 고객은 앱에서 먼저 접수 번호를 받아야 합니다.",
    }  # fmt: skip
    rows = standard.compare(std(), doc(mine, [n for n in NAMES if n != "주소변경통지"]))
    got = {r["kind"]: r for r in rows}
    assert set(got) == {"뒤집힘", "숫자", "추가", "없음"} and len(rows) == 4
    assert "운용하지 않습니다" in got["뒤집힘"]["text"] and "받을 수" in got["뒤집힘"]["standard"]  # fmt: skip
    assert "20일" in got["숫자"]["text"] and got["추가"]["page"] == 2
    hint = standard.hints(rows)
    assert "운용하지 않습니다" in hint and "주소변경통지" not in hint


def test_line_break_inside_a_number_is_not_a_difference():
    mine = STD | {"청약의 철회": STD["청약의 철회"].replace("15일", "1\n5일")}
    assert standard.compare(std(), doc(mine)) == []


def test_list_number_is_not_read_as_a_count():
    item = "계약자는 다음 경우 철회할 수 없습니다.\n1. 회사가 건강진단을 지원하는 계약인 경우"
    mine = STD | {
        "청약의 철회": STD["청약의 철회"] + "\n1. 회사가 건강진단을 지원하는 계약"
    }
    base = {"별빛": [{"title": x["title"], "text": item if x["title"] == "청약의철회" else x["text"]} for x in std()["별빛보험"]]}  # fmt: skip
    rows = standard.compare(base, doc(mine))
    assert not [r for r in rows if r["text"].startswith("1.")]


def test_other_kinds_of_documents_get_nothing():
    pages = [{"doc_id": "P", "page": 1, "text": "제1조(목적) 도서관 이용 규칙입니다."}]
    assert standard.compare(std(), pages) == []


@pytest.mark.parametrize("differs", ["", "- [뒤집힘] 대출"])
def test_hint_reaches_the_author_only_when_given(differs):
    class Seen(Exception):
        pass

    def chat(messages, _):
        raise Seen(messages[-1]["content"])

    pages = [{"doc_id": "D1", "page": 1, "text": "가", "chunk_id": "c"}]
    with pytest.raises(Seen) as e:
        author_whole.write("D1", pages, 1, {"open": chat}, "", differs)
    assert ("<differs>" in str(e.value)) is bool(differs)
