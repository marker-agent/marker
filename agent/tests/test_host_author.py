"""호스트 출제(authoring) · Jev 채점(jevgrade) · 리랭커(rerank). 진짜 LLM · Jev · 리랭커 모델 없이.

예시 문서 · 질문은 지어낸 것 (test_agentic의 가상 쇼핑몰 환불 규정).
"""

from __future__ import annotations

import json

import pytest
from agentic import authoring, jevgrade, metrics, report_html
from agentic.mcp_server import Tools
from agentic.rag import Library
from agentic.rerank import CrossReranker, pieces
from agentic.runtime import Runtime
from agentic.state import Budget
from test_agentic import P2, PAGES, FakeChat, bot_conf, handlers

Q14 = "일반 상품은 수령 후 14일 이내에 환불할 수 있습니다."
Q30 = "불량 상품은 수령 후 30일 이내에 환불 또는 교환할 수 있습니다."


# ── 리랭커 ────────────────────────────────────────────────


def test_pieces_split_by_size():
    assert pieces("가" * 1100) == ["가" * 500, "가" * 500, "가" * 100]
    assert pieces("  ") == []


def test_reranker_orders_by_best_piece_and_keeps_hybrid_score():
    hits = [
        {"chunk_id": "a", "text": "배송 3일", "score": 0.9},
        {"chunk_id": "b", "text": "환불 14일", "score": 0.2},
    ]
    rr = CrossReranker(
        score_pairs=lambda pairs: [("환불" in s) * 5.0 for _, s in pairs]
    )
    got = rr.rerank("환불 기한", hits, 1)
    assert [h["chunk_id"] for h in got] == ["b"]
    assert got[0]["hybridScore"] == 0.2 and got[0]["score"] == 5.0


def test_library_hybrid_reranks_wider_pool():
    seen = {}

    def score(pairs):
        seen["n"] = len({s for _, s in pairs})
        return [("30일" in s) * 1.0 for _, s in pairs]

    lib = Library(PAGES, reranker=CrossReranker(score_pairs=score))
    top = lib.hybrid("환불 기한", 1)
    assert top[0]["chunk_id"] == "shop-p2"
    assert seen["n"] == 3  # k=1이어도 후보는 넓게(최대 20) 가져와 다시 정렬


# ── Jev 채점 ──────────────────────────────────────────────


class FakeDecider:
    def __init__(self, choice, conf, fail=False):
        self.choice, self.conf, self.fail, self.states = choice, conf, fail, []

    def choose(self, state, options, instructions=""):
        if self.fail:
            raise TimeoutError("느림")
        assert set(options) == set(jevgrade.OPTIONS)
        self.states.append(state)
        return self.choice, self.conf


CARD = {"intended": "14일 이내 가능", "quote": Q14}


def test_jev_wrong_goes_to_llm_by_default():
    # 12/29 하윤: '맞음'만 믿고, 확신 있는 '틀림'은 LLM 채점이 최종
    jv = jevgrade.JevGrader(FakeDecider("틀림", 0.99)).judge("q", CARD, "a", None)
    assert jv["verdict"] == "contradiction" and not jv["confident"]
    out = jevgrade.apply(jv, {"verdict": "grounded", "decision": "맞음"})
    assert out["judge"] == "llm" and out["verdict"] == "grounded" and out["escalated"]
    ok = jevgrade.JevGrader(FakeDecider("맞음", 0.99)).judge("q", CARD, "a", None)
    assert ok["confident"]


def test_jev_confident_wins_and_records_llm_agreement():
    g = jevgrade.JevGrader(FakeDecider("틀림", 0.93), trust_wrong=True)
    jv = g.judge("15일째 환불돼요?", CARD, "네 됩니다", None)
    assert jv["confident"] and jv["verdict"] == "contradiction"
    out = jevgrade.apply(jv, {"verdict": "grounded", "decision": "맞음"})
    assert out["judge"] == "jev" and out["verdict"] == "contradiction"
    assert out["jevAgree"] is False and out["llm"]["verdict"] == "grounded"


def test_jev_low_confidence_or_error_goes_to_llm():
    for d in (FakeDecider("맞음", 0.5), FakeDecider("맞음", 0.99, fail=True)):
        jv = jevgrade.JevGrader(d).judge("q", CARD, "a", None)
        out = jevgrade.apply(jv, {"verdict": "partial", "decision": "틀림"})
        assert (
            out["judge"] == "llm" and out["escalated"] and out["verdict"] == "partial"
        )
    with pytest.raises(ValueError):
        jevgrade.apply({"confident": False}, None)


def test_jev_state_has_intended_quote_and_clarified():
    d = FakeDecider("맞음", 0.9)
    jevgrade.JevGrader(d).judge("q", CARD, "봇 답", "불량 상품")
    s = d.states[0]
    assert "기대 답: 14일 이내 가능" in s and Q14 in s and "불량 상품" in s


def _suite(path):
    s = {
        "suite_id": "t",
        "personas": [],
        "questions": [
            {
                "qid": "H001",
                "question": "일반 상품 10일째 환불돼요?",
                "origin": "host-author",
                "intended": "네, 14일 이내라 가능",
                "intended_quote": Q14,
                "chunk_id": "shop-p1",
                "skill": "조건 적용",
            }
        ],
    }
    path.write_text(json.dumps(s, ensure_ascii=False), encoding="utf-8")
    return s


@pytest.mark.parametrize("shadow", [True, False])
def test_regression_uses_jev_only_without_shadow(fake_bot, tmp_path, shadow):
    bot = fake_bot([(200, {"answer": "네, 14일 이내라서 가능해요."})])
    chat = FakeChat(handlers())
    rt = Runtime(
        tmp_path,
        chat_factory=lambda: chat,
        page_reader=lambda _: PAGES,
        use_embed=False,
        jev_grader=jevgrade.JevGrader(
            FakeDecider("맞음", 0.95), shadow=shadow, sample=0
        ),
    )
    s = _suite(tmp_path / "s.json")
    rid = rt.start(
        "regression",
        bot_conf(bot.url),
        "shop",
        suite=s,
        budget=Budget(1),
        background=False,
    )
    v = rt.store.load(rid)["items"][0]["verdict"]
    assert v["judge"] == ("llm" if shadow else "jev") and v["verdict"] == "grounded"
    names = {n for n, _ in chat.calls}
    if shadow:
        assert v["jevAgree"] is True and "direct_verdict" in names
    else:
        assert "llm" not in v and "direct_verdict" not in names


# ── 호스트 출제 검증 ──────────────────────────────────────


def recheck(answers):
    """다시 풀기 가짜: 질문 순서대로 답 (글이면 인용은 14일 조항, (답, 인용)이면 그 인용)."""
    answers = [a if isinstance(a, tuple) else (a, Q14) for a in answers]

    def h(user):
        n = user.split("<questions>")[1].count("\n") - 1
        return {
            "items": [
                {
                    "answer": answers[i][0],
                    "in_doc": True,
                    "quote": answers[i][1],
                    "missing_condition": "",
                    "stage_mix": "",
                    "other_answer": "",
                    "common_knowledge": False,
                }
                for i in range(n)
            ]
        }

    return h


def host_q(**kw):
    q = {
        "doc": "shop",
        "type": "조건 적용",
        "question": "택배로 받은 운동화가 마음에 안 들어요. 받은 지 10일째인데 환불할 수 있나요?",
        "answer": "네, 수령 후 14일 이내라 환불할 수 있습니다.",
        "evidence": [{"page": 1, "quote": Q14}],
    }
    q.update(kw)
    return q


def test_vet_keeps_good_drops_fake_quote_and_value_mismatch():
    chat = FakeChat(
        {
            "recheck": recheck(
                ["네, 14일 이내라 가능합니다.", ("30일 이내 환불 가능합니다.", Q30)]
            )
        }
    )
    lib = Library(PAGES)
    recs = authoring.vet_questions(
        lib,
        [
            host_q(),
            host_q(evidence=[{"page": 1, "quote": "원문에 없는 문장"}]),
            host_q(
                question="택배로 받은 일반 운동화를 25일째 환불하고 싶어요. 언제까지 되나요?",
                answer="수령 후 14일 이내까지만 됩니다.",
            ),
        ],
        chat,
    )
    assert [r["disposition"] for r in recs] == ["사용", "제외", "제외"]
    assert "인용이 원문에 없음" in recs[1]["why"]
    assert recs[0]["q"]["evidence"][0]["chunkId"] == "shop-p1"
    assert (
        len(chat.calls) == 1
    )  # 문서 하나에 다시 풀기 한 번 (코드에서 걸린 문항은 안 보냄)


def test_vet_clarify_type_needs_missing_condition():
    chat = FakeChat({"recheck": recheck(["14일 이내 가능"])})
    recs = authoring.vet_questions(
        Library(PAGES),
        [
            host_q(
                type="되묻기",
                clarify_with="불량 상품입니다",
                question="받은 지 20일 된 물건도 환불돼요?",
            )
        ],
        chat,
    )
    assert recs[0]["disposition"] == "사람 확인"
    assert recs[0]["flags"][0].startswith("다른 답 가능")
    bad = authoring.vet_questions(Library(PAGES), [host_q(type="되묻기")], chat)
    assert "clarify_with" in bad[0]["why"]


def test_suite_accumulates_and_skips_same_question(tmp_path):
    p = tmp_path / "suites" / "a.json"
    rec = {
        "disposition": "사용",
        "q": authoring._normalize(host_q(evidence=[{"page": 2, "quote": Q30}])),
    }
    rec["q"]["evidence"][0]["chunkId"] = "shop-p2"
    authoring.add_to_suite(p, "t", authoring.to_questions([rec]))
    s = authoring.add_to_suite(p, "t", authoring.to_questions([rec]))
    assert [q["qid"] for q in s["questions"]] == ["H001"]
    q = s["questions"][0]
    assert q["chunk_id"] == "shop-p2" and q["intended_quote"] == Q30
    assert q["origin"] == "host-author" and s["hash"]


def test_mcp_submit_questions_writes_suite_inside_runs_only(tmp_path):
    chat = FakeChat({"recheck": recheck(["네, 14일 이내라 가능합니다."])})
    rt = Runtime(
        tmp_path,
        chat_factory=lambda: chat,
        page_reader=lambda _: PAGES,
        use_embed=False,
    )
    t = Tools(rt)
    assert "submit_questions" in t.authoring_guide()["guide"]
    assert t.list_documents("shop")["documents"][0]["pages"] == 3
    assert len(t.read_pages("shop", "shop", 1, 99)["pages"]) == 3
    assert t.search_docs("shop", "불량 환불", 1)["hits"][0]["text"] == P2
    got = t.submit_questions("shop", json.dumps([host_q()], ensure_ascii=False))
    assert got["used"] == 1 and got["suiteSize"] == 1
    assert json.loads(open(got["suite"], encoding="utf-8").read())["questions"]
    with pytest.raises(ValueError):
        t.submit_questions("shop", "[]", suite=str(tmp_path.parent / "x.json"))


def test_cli_flags_build_reranker_and_jev(tmp_path, monkeypatch):
    from agentic import __main__ as cli

    monkeypatch.setattr(cli, "serve", lambda rt: rt)
    monkeypatch.setenv("JEV_API_KEY", "test-not-a-key")
    rt = cli.main(["--runs", str(tmp_path), "--no-embed", "--rerank", "mcp"])
    assert rt.reranker.model_name == "BAAI/bge-reranker-v2-m3" and rt.jev_grader is None
    rt = cli.main(
        ["--runs", str(tmp_path), "--no-embed", "--rerank", "--jev-grade", "mcp"]
    )
    assert rt.reranker.model_name == "BAAI/bge-reranker-v2-m3"
    assert rt.jev_grader.shadow and rt.jev_grader.threshold == 0.8
    assert rt.jev_grader.trust_wrong is False  # 기본은 '맞음'만 확정
    for flag, want in (("--jev-trust-wrong", True), ("--jev-trust-ok-only", False)):
        rt = cli.main(
            ["--runs", str(tmp_path), "--no-embed", "--jev-grade", flag, "mcp"]
        )
        assert rt.jev_grader.trust_wrong is want
    assert rt.load_docs  # 리랭커는 쓸 때만 모델을 불러옴


def test_get_status_waits_until_progress(tmp_path, monkeypatch):
    from agentic import mcp_server

    rt = Runtime(tmp_path, page_reader=lambda _: PAGES, use_embed=False)
    seq = iter([0, 0, 0, 1])
    monkeypatch.setattr(
        rt, "status", lambda rid: {"status": "running", "asked": next(seq)}
    )
    monkeypatch.setattr(mcp_server, "WAIT_STEP", 0)
    assert Tools(rt).get_status("r", wait_seconds=60)["asked"] == 1
    monkeypatch.setattr(rt, "status", lambda rid: {"status": "running", "asked": 0})
    assert Tools(rt).get_status("r")["asked"] == 0  # 기본은 바로 답함


def test_jev_sample_keeps_claim_check_on_some_confident_answers(fake_bot, tmp_path):
    bot = fake_bot(
        [
            (
                200,
                {
                    "answer": "네, 14일 이내라서 가능해요.",
                    "sources": [{"source": "shop.pdf", "page": 1, "text": Q14}],
                },
            )
        ]
        * 3
    )
    chat = FakeChat(handlers())
    rt = Runtime(
        tmp_path,
        chat_factory=lambda: chat,
        page_reader=lambda _: PAGES,
        use_embed=False,
        jev_grader=jevgrade.JevGrader(
            FakeDecider("맞음", 0.95), shadow=False, sample=2
        ),
    )
    s = _suite(tmp_path / "s.json")
    s["questions"] = [dict(s["questions"][0], qid=f"H00{i}") for i in (1, 2, 3)]
    rid = rt.start(
        "regression",
        bot_conf(bot.url),
        "shop",
        suite=s,
        budget=Budget(3),
        background=False,
    )
    items = rt.store.load(rid)["items"]
    assert [bool(i["verdict"].get("jevSample")) for i in items] == [True, False, True]
    assert "llm" in items[0]["verdict"] and "llm" not in items[1]["verdict"]
    m = metrics.compute(items)
    assert m["jev"] == {"confirmed": 3, "noClaimCheck": 1, "sampled": 2, "disagree": []}


def test_shadow_keeps_llm_verdict_when_jev_disagrees(fake_bot, tmp_path):
    """12/29 영동: 1/4까지 Jev는 기록만. Jev가 확신한 '맞음'이어도 LLM이 틀렸다고 하면 틀림."""
    bot = fake_bot([(200, {"answer": "14일 미만만 가능합니다."})])
    chat = FakeChat(handlers())
    rt = Runtime(
        tmp_path,
        chat_factory=lambda: chat,
        page_reader=lambda _: PAGES,
        use_embed=False,
        jev_grader=jevgrade.JevGrader(FakeDecider("맞음", 0.99)),
    )
    s = _suite(tmp_path / "s.json")
    rid = rt.start("regression", bot_conf(bot.url), "shop", suite=s, budget=Budget(1), background=False)  # fmt: skip
    items = rt.store.load(rid)["items"]
    v = items[0]["verdict"]
    assert v["judge"] == "llm" and v["decision"] == "틀림" and v["jevAgree"] is False
    m = metrics.compute(items)
    assert m["accuracy"]["overall"]["k"] == 0
    assert m["jev"] == {"shadow": True, "confident": 1, "disagree": [items[0]["qid"]]}
    assert "Jev는 기록만" in report_html.render(m, items)
