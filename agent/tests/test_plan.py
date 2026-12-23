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
        "질의 구성": 2,
        "그림 · 스캔 읽기": 1,
        "말투 견고성": 3,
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
    group = [c for c in a["cells"] if c["skill"] == "말투 견고성"]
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
        if c["region"] not in ("topic",) and c["skill"] != "말투 견고성"
    ]
    assert len(pages_used) == len(set(pages_used))  # 같은 쪽은 한 번만


def test_short_when_regions_run_out():
    a = make_plan(Library(pages()), {"그림 · 스캔 읽기": 5}, seed=1)
    assert len(a["cells"]) == 3 and a["short"] == ["그림 · 스캔 읽기"] * 2
    assert set(DEFAULT_MIX) <= set(
        __import__("agentic.plan", fromlist=["SKILLS"]).SKILLS
    )


def test_multi_query_cells_take_scattered_non_adjacent_pages():
    # 같은 주제(과태료)가 떨어진 쪽 세 곳에 다른 말로 흩어진 문서
    topic = "과태료 부과 기준과 감경 사유를 안내합니다. "
    texts = {
        2: topic * 10 + "신고하지 않으면 과태료 100만원.",
        3: "운영 시간 안내. " * 40,
        5: topic * 10 + "두 번째 위반은 가중합니다.",
        6: "주차 안내. " * 40,
        8: topic * 10 + "자진 신고하면 절반으로 줄입니다.",
    }
    pages = [
        {"doc_id": "d", "source": "d.pdf", "page": n, "text": t}
        for n, t in texts.items()
    ]
    pages.append({"doc_id": "d", "source": "d.pdf", "page": 1, "text": "표지"})
    plan = make_plan(Library(pages), {"다중 질의": 1}, seed=3)
    (cell,) = plan["cells"]
    nums = sorted(int(p.rsplit("-p", 1)[1]) for p in cell["pages"])
    assert cell["region"] == "scatter" and len(nums) == 3
    assert all(b - a > 1 for a, b in zip(nums, nums[1:]))  # 바로 옆 쪽은 안 묶음


def test_mix_adapts_to_documents():
    from agentic.plan import adapt_mix

    def reg(table, image, body=100):
        return {
            "d": {
                "body": [0] * body,
                "table": [0] * table,
                "image": [0] * image,
                "pair": [0] * body,
                "scatter": [0] * body,
                "cond": [0] * body,
                "value": [0] * body,
                "topic": [0],
            }
        }

    base, why0 = adapt_mix(reg(table=35, image=10), 30)
    assert base == DEFAULT_MIX  # 기준값과 같은 문서면 기본 비율 그대로
    many, why = adapt_mix(reg(table=90, image=0), 30)
    assert "그림 · 스캔 읽기" not in many and sum(many.values()) == 30
    assert many["질의 구성"] > DEFAULT_MIX["질의 구성"]  # 표가 많으면 늘림
    assert (
        why["그림 · 스캔 읽기"]["count"] == 0
        and "없음" in why["그림 · 스캔 읽기"]["note"]
    )
    few, _ = adapt_mix(reg(table=2, image=1), 200)
    assert (
        few["질의 구성"] <= 2 and few["그림 · 스캔 읽기"] <= 1
    )  # 고를 쪽 수보다 많이 안 줌
    assert sum(few.values()) == 200


def test_rounding_gives_leftovers_to_largest_remainders():
    from agentic.plan import adapt_mix

    r = {
        "d": {
            "body": [0] * 353,
            "table": [0] * 123,
            "image": [0] * 35,
            "pair": [0] * 343,
            "scatter": [0] * 332,
            "cond": [0] * 236,
            "value": [0] * 119,
            "topic": [0],
        }
    }
    got, _ = adapt_mix(
        r, 30
    )  # 공공 실측 구역 수 → 기본 비율 그대로여야 함 (3.98 → 4, 1.98 → 2)
    assert got == DEFAULT_MIX


def test_personas_by_doc_only_ask_about_their_own_document():
    by_doc = {
        "doc1": [{"name": "건물 관리인", "role": "doc1을 쓰는 사람"}],
        "doc2": [{"name": "보호자", "role": "doc2를 쓰는 사람"}],
    }
    plan = make_plan(
        Library(pages()),
        {"질의 확장": 6, "질의 변환": 3},
        seed=2,
        personas_by_doc=by_doc,
    )
    for c in plan["cells"]:
        allowed = {"일반인"} | {p["name"] for p in by_doc.get(c["doc"], [])}
        assert c["persona"] in allowed, c
    assert {c["persona"] for c in plan["cells"]} - {
        "일반인"
    }  # 문서 사람도 실제로 배정됨
    gen = sum(c["persona"] == "일반인" for c in plan["cells"])
    assert gen >= 0.3 * len(plan["cells"]) - 1  # 문서마다 목록이 달라도 일반인 30% 이상
