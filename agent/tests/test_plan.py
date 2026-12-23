"""출제 계획표 1단계 (구역 뽑기 + 칸 배정, LLM 없음). 예시 문서는 지어낸 것."""

from agentic.plan import DEFAULT_MIX, make_plan, regions
from agentic.rag import Library

FILL = "이 안내는 가상의 동네 규정을 설명합니다. " * 12


def pages():
    out = []
    for d in ("doc1", "doc2", "doc3"):
        out.append({"doc_id": d, "source": f"{d}.pdf", "page": 1, "text": "표지"})
        out.append(
            {
                "doc_id": d,
                "source": f"{d}.pdf",
                "page": 2,
                "text": FILL
                + "신청은 30일 이내에 합니다. 다만 노인은 60일 이내, 장애인인 경우 90일입니다. 학생은 제외합니다. 수수료 5,000원, 10명 이상.",
            }
        )
        out.append(
            {
                "doc_id": d,
                "source": f"{d}.pdf",
                "page": 3,
                "text": FILL
                + "\n[표] 요금표\n| 구분 | 요금 |\n| --- | --- |\n| 소형 | 100원 |\n| 대형 | 300원 |\n제2조에 따라 신청합니다.",
            }
        )
        out.append(
            {
                "doc_id": d,
                "source": f"{d}.pdf",
                "page": 4,
                "text": "제2조 (신청) " + FILL,
                "scan": {"image_rich": True},
                "ocr": {"engines": {"rapidocr": {"chars": 40}}},
            }
        )
    return out


def test_regions_find_each_kind():
    r = regions(Library(pages()))["doc1"]
    assert {c["page"] for c in r["table"]} == {3}
    assert {c["page"] for c in r["image"]} == {4}
    assert {c["page"] for c in r["cond"]} == {2} and {
        c["page"] for c in r["value"]
    } == {2}
    assert any(c.get("pair") for c in r["pair"])
    assert all(c["page"] != 1 for c in r["body"])  # 표지는 본문에서 뺌


def test_plan_is_deterministic_and_fills_what_it_can():
    mix = {
        "질의 구성·표": 2,
        "질의 구성·그림": 1,
        "다중 질의": 3,
        "함정": 1,
        "하위 질의": 2,
    }
    a = make_plan(Library(pages()), mix, seed=7)
    b = make_plan(Library(pages()), mix, seed=7)
    assert a["hash"] == b["hash"] and a["cells"] == b["cells"]
    got = {}
    for c in a["cells"]:
        got[c["skill"]] = got.get(c["skill"], 0) + 1
    assert got == mix and a["short"] == []
    group = [c for c in a["cells"] if c["skill"] == "다중 질의"]
    assert len({c["group"] for c in group}) == 1 and [c["level"] for c in group] == [
        "L1",
        "L2",
        "L3",
    ]
    assert {c["persona"] for c in a["cells"]} == {
        "일반인"
    }  # 페르소나를 안 주면 일반인만
    pages_used = [
        c["pages"][0]
        for c in a["cells"]
        if c["region"] not in ("topic",) and c["skill"] != "다중 질의"
    ]
    assert len(pages_used) == len(set(pages_used))  # 같은 쪽은 한 번만


def test_short_when_regions_run_out():
    a = make_plan(Library(pages()), {"질의 구성·그림": 5}, seed=1)
    assert len(a["cells"]) == 3 and a["short"] == ["질의 구성·그림"] * 2
    assert set(DEFAULT_MIX) <= set(
        __import__("agentic.plan", fromlist=["SKILLS"]).SKILLS
    )
