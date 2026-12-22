"""Code Mode API(agentic.api)와 MCP get_report 요약. LLM · 봇은 가짜."""

from __future__ import annotations

import json
from pathlib import Path

from agentic.api import Marker
from agentic.mcp_server import Tools
from test_agentic import PAGES, FakeChat, bot_conf, handlers


def _marker(tmp_path):
    chat = FakeChat(
        handlers(
            next_action=lambda u: {
                "action": "finish",
                "target": "",
                "focus": "",
                "why": "끝",
            }
        )
    )
    return Marker(
        tmp_path / "runs",
        chat_factory=lambda: chat,
        use_embed=False,
        page_reader=lambda d: [dict(p) for p in PAGES],
    )


def test_code_mode_script_filters_wrong_items_without_full_report(fake_bot, tmp_path):
    bot = fake_bot(
        [
            (200, {"answer": "14일 미만만 가능합니다."}),
            (200, {"answer": "네, 가능해요."}),
        ]
    )
    m = _marker(tmp_path)
    seeds = [
        {"id": "S1", "text": "일반 상품 10일째 환불돼요?"},
        {"id": "S2", "text": "일반 상품 3일째 환불돼요?"},
    ]
    run = m.explore(bot_conf(bot.url), "docs", seeds=seeds, max_questions=2)
    assert run.status()["status"] == "done"
    # 호스트가 짤 법한 스크립트: 틀린 것만 골라 원인 · 근거만 뽑기
    wrong = run.wrong()
    assert [i["qid"] for i in wrong] == ["S1"]
    e = run.explain("S1")
    assert e["verdict"] == "contradiction" and "14일" in e["evidence"]
    assert [i["qid"] for i in run.items(verdict="grounded")] == ["S2"]
    assert run.events("graded") and m.runs() == [run.id]
    assert Path(run.files()["state"]).exists()
    # 다시 열기 · 회귀 비교
    again = m.run(run.id)
    assert again.items()[0]["question"] == seeds[0]["text"]


def test_mcp_get_report_is_summary_with_file_paths(fake_bot, tmp_path):
    bot = fake_bot([(200, {"answer": "14일 미만만 가능합니다."})])
    m = _marker(tmp_path)
    run = m.explore(
        bot_conf(bot.url),
        "docs",
        seeds=[{"id": "S1", "text": "일반 상품 10일째 환불돼요?"}],
        max_questions=1,
    )
    t = Tools(m.rt)
    s = t.get_report(run.id)
    assert s["wrong"] == 1 and s["verdicts"] == {"contradiction": 1}
    assert (
        s["findings"][0]["exampleQids"] == ["S1"] and "examples" not in s["findings"][0]
    )
    full = json.loads(Path(s["files"]["report"]).read_text(encoding="utf-8"))
    assert full["findings"][0]["examples"][0]["qid"] == "S1"  # 자세한 건 파일에
    # 요약에는 봇 답 · 근거 원문이 안 들어감 (문항이 늘어도 요약 크기는 거의 그대로)
    assert "14일 미만만" not in json.dumps(s, ensure_ascii=False)
    assert "14일 미만만" in json.dumps(full, ensure_ascii=False)
    assert t.get_report(run.id, full=True)["findings"][0]["examples"]
