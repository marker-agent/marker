"""같은 프로세스에서 다시 돌리기 · 비용 세기 · 저장하는 주소 (12/29 영동 #364 리뷰 Nit). LLM · 봇은 가짜."""

import json

from agentic import runtime
from agentic.llm import PRICES, Meter, Metered
from agentic.runtime import Runtime
from agentic.state import Budget, RunState, Store
from evidence.ocr import add_page_text, vlm_reader
from judge.llm import CachedChat, Reply
from test_agentic import PAGES, FakeChat, bot_conf, handlers

# ── 다시 채점하면 캐시를 쓴다 ─────────────────────────────


def test_regrade_in_the_same_process_calls_no_llm(fake_bot, tmp_path):
    bot = fake_bot([(200, {"answer": "14일 이내에 환불할 수 있어요."})] * 3)
    llm = FakeChat(handlers())
    rt = Runtime(tmp_path / "runs", chat_factory=lambda: CachedChat(llm, tmp_path / "c.jsonl"), page_reader=lambda _: PAGES, use_embed=False)  # fmt: skip
    suite = {"suite_id": "s", "questions": [{"qid": "Q1", "question": "며칠 안에 환불돼요?", "answer": "14일"}]}  # fmt: skip
    rid = rt.start("regression", bot_conf(bot.url), "shop", suite=suite, background=False)  # fmt: skip
    before = len(llm.calls)
    assert before > 0
    new = rt.regrade(rid, "shop")
    assert len(llm.calls) == before
    a, b = rt.store.load(rid)["items"], rt.store.load(new)["items"]
    assert a[0]["verdict"]["verdict"] == b[0]["verdict"]["verdict"]


def test_retry_inside_one_run_still_asks_again(tmp_path):
    """한 실행 안의 두 번째 시도(판정 검사에 걸려 다시 묻기)는 첫 답을 되돌려주면 안 됨."""
    llm = FakeChat({"x": lambda _: {}})
    fmt = {"type": "json_schema", "json_schema": {"name": "x"}}
    rt = Runtime(tmp_path, chat_factory=lambda: CachedChat(llm, tmp_path / "c.jsonl"), use_embed=False)  # fmt: skip
    msgs = [{"role": "user", "content": "q"}]
    one = rt.run_chat()
    one(msgs, fmt), one(msgs, fmt)
    assert len(llm.calls) == 2
    two = rt.run_chat()
    two(msgs, fmt), two(msgs, fmt)
    assert len(llm.calls) == 2


# ── 그림 쪽 VLM 비용 ─────────────────────────────────


def _scan_pages():
    flagged = dict(PAGES[0], scan={"needs_ocr": True})
    read = vlm_reader(lambda m, f: Reply("그림 글", 1_000_000, 100_000))
    return add_page_text([flagged, *PAGES[1:]], "d.pdf", "vlm", readers={"vlm": read}, render=lambda *_: b"png")  # fmt: skip


def test_vlm_tokens_are_kept_on_the_page():
    info = _scan_pages()[0]["ocr"]["engines"]["vlm"]
    assert info["tokens"] == [1_000_000, 100_000]


def test_vlm_cost_counts_once_in_the_run_budget(fake_bot, tmp_path):
    bot = fake_bot([(200, {"answer": "14일"})] * 5)
    rt = Runtime(tmp_path / "runs", chat_factory=lambda: FakeChat(handlers()), page_reader=lambda _: _scan_pages(), use_embed=False)  # fmt: skip
    suite = {"suite_id": "s", "questions": [{"qid": "Q1", "question": "며칠 안에 환불돼요?", "answer": "14일"}]}  # fmt: skip
    usages = []
    for _ in range(2):
        rid = rt.start("regression", bot_conf(bot.url), "shop", suite=suite, budget=Budget(1, 0, 9.0), background=False)  # fmt: skip
        usages.append(rt.store.load(rid)["usage"])
    pin, pout = PRICES["gpt-5.4-nano"]
    assert usages[0]["byPart"]["docs.vlm"] == round(pin + pout / 10, 4)
    assert "docs.vlm" not in usages[1]["byPart"]  # 이미 읽은 문서는 다시 안 셈


def test_pages_from_the_saved_file_cost_nothing(tmp_path, monkeypatch):
    (tmp_path / "shop.pdf").write_bytes(b"x")
    monkeypatch.setattr("evidence.reader.read_pdf", lambda *a, **k: _scan_pages())
    first = runtime.read_docs(tmp_path, tmp_path / "cache")
    again = runtime.read_docs(tmp_path, tmp_path / "cache")
    assert runtime.vlm_usd(first) > 0 and runtime.vlm_usd(again) == 0
    assert [p["text"] for p in first] == [p["text"] for p in again]


# ── 표에 없는 모델 ─────────────────────────────────


def test_unknown_model_uses_the_most_expensive_price():
    m = Meter()
    m.add("x", "some-new-model", 1_000_000, 1_000_000)
    assert m.usd == max(p[0] for p in PRICES.values()) + max(
        p[1] for p in PRICES.values()
    )


def test_chat_without_a_model_name_is_unknown_too():
    m = Meter()
    Metered(lambda *_: Reply("{}", 1_000_000, 0), m, "x")([], {})
    assert m.usd == max(p[0] for p in PRICES.values())


# ── 저장하는 봇 주소 ─────────────────────────────────


def test_saved_bot_url_has_no_query_or_login(tmp_path):
    url = "https://me:pw-1234@bot.example.com:8443/v1/chat?api_key=fake-key-1234#frag-1"
    st = RunState("r1", "regression", {"name": "b", "url": url}, Budget())
    Store(tmp_path).save(st)
    text = (tmp_path / "r1/state.json").read_text(encoding="utf-8")
    assert json.loads(text)["bot"]["url"] == "https://bot.example.com:8443/v1/chat"
    for secret in ("fake-key-1234", "pw-1234", "frag-1"):
        assert secret not in text
    assert st.bot["url"] == url  # 부를 때 쓰는 주소는 그대로
