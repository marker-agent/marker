"""개발자 화면 (ui/dashboard.py, #213). 결과 파일만 읽어서 화면 데이터를 만든다. 값은 모두 지어낸 것."""

import json
import re

import pytest
from ui.dashboard import build, render

KEY = "sk-test-FAKEKEY1234567890"


def verdict(qid, v, judge="llm", cost=0.001, seconds=1.5, base_url=None, **kw):
    return {
        "questionId": qid,
        "botName": "bot-a",
        "botVersion": "v1",
        "verdict": v,
        "judge": judge,
        "escalated": judge == "llm",
        "reason": f"{qid} 이유",
        "missingPoints": [],
        "flags": kw.get("flags", []),
        "checks": {"refusal": False},
        "type": "short",
        "m1": {
            "model": "gpt-x",
            "seconds": seconds,
            "cost_usd": cost,
            "tries": 1,
            "setup": {
                "model": "gpt-x",
                "reasoning_effort": "low",
                "prompt": "p-1",
                "grep": None,
                "base_url": base_url,
            },
        },
    }


def write(tmp_path, name, rows):
    p = tmp_path / name
    p.write_text(
        "\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n",
        encoding="utf-8",
    )
    return p


def files(tmp_path, base_url=None):
    verdicts = write(
        tmp_path,
        "m2_run1.jsonl",
        [
            verdict("Q1", "grounded", base_url=base_url),
            verdict("Q2", "partial", base_url=base_url),  # 사람은 정답 → 헛경보
            verdict(
                "Q3",
                "contradiction",
                judge="rule",
                cost=0.0,
                seconds=0.01,
                base_url=base_url,
            ),
            verdict("Q4", None, flags=["judge_failed"], base_url=base_url),
        ],
    )
    answers = write(
        tmp_path,
        "answers.jsonl",
        [
            {
                "questionId": q,
                "botName": "bot-a",
                "botVersion": "v1",
                "question": f"{q} 질문 </script><b>",
                "answer": f"{q} 답",
                "gold_answer": "정답",
                "gold_pages": "[3]",
                "sources": "[{'source': 'doc.pdf', 'page': 3, 'text': '원문'}]",
                "latency_ms": "1200",
            }
            for q in ("Q1", "Q2", "Q3", "Q4")
        ],
    )
    labels = tmp_path / "labels.csv"
    labels.write_text(
        "id,version,label\nQ1,v1,정답\nQ2,v1,정답\nQ3,v1,부분\nQ4,v1,오답\n",
        encoding="utf-8",
    )
    return verdicts, answers, labels


def test_numbers_for_developer_screen(tmp_path):
    v, a, lab_csv = files(tmp_path)
    run = build([v], a, lab_csv, env={})["runs"][0]
    s = run["summary"]
    assert (s["n"], s["wrong"], s["partial"], s["correct"], s["judgeFailed"]) == (
        4,
        1,
        1,
        1,
        1,
    )
    assert (
        s["toLlm"] == 3 and s["toLlmRate"] == 0.75
    )  # rule로 끝난 답은 LLM으로 안 넘김
    assert s["costTotalUsd"] == 0.003 and s["secondsPerAnswer"] == 1.13
    assert run["markerVersion"] == "m2"


def test_partial_counts_as_wrong_against_human_labels(tmp_path):
    v, a, lab_csv = files(tmp_path)
    run = build([v], a, lab_csv, env={})["runs"][0]
    q2 = next(i for i in run["items"] if i["id"] == "Q2")
    assert q2["binary"] == "틀림" and q2["human"] == "정답"
    lab = run["labels"]
    # Q1 정답/맞음 TN, Q2 정답/부분 FP, Q3 부분/오답 TP, Q4는 판정 실패라 빠지고 이유가 남음
    assert lab["confusion"] == {"TP": 1, "FN": 0, "FP": 1, "TN": 1}
    assert lab["excluded"] == {"판정 실패(null)": 1}


def test_items_carry_question_answer_and_pages(tmp_path):
    v, a, lab_csv = files(tmp_path)
    q1 = build([v], a, lab_csv, env={})["runs"][0]["items"][0]
    assert q1["question"].startswith("Q1 질문") and q1["answer"] == "Q1 답"
    assert q1["goldPages"] == [3]
    assert q1["sources"] == [{"source": "doc.pdf", "page": 3, "text": "원문"}]


def test_no_labels_no_card(tmp_path):
    v, a, _ = files(tmp_path)
    data = build([v], a, None, env={})
    assert data["runs"][0]["labels"] is None and data["labelsFile"] is None


def test_key_values_and_urls_never_reach_the_page(tmp_path):
    v, a, lab_csv = files(tmp_path, base_url=f"https://llm.example.com/v1?key={KEY}")
    data = build([v], a, lab_csv, env={"OPENAI_API_KEY": KEY})
    assert data["keys"]["OPENAI_API_KEY"] is True  # 있다는 것만
    html = render(data)
    assert KEY not in html and "llm.example.com" not in html
    assert "base_url" not in json.dumps(data)


def test_render_keeps_script_tag_closed(tmp_path):
    """질문 글에 </script>가 있어도 데이터가 스크립트를 끊지 않음"""
    v, a, lab_csv = files(tmp_path)
    html = render(build([v], a, lab_csv, env={}))
    blob = re.search(r"const DATA=(.*?);\nlet RUN", html, re.S).group(1)
    assert "</script>" not in blob
    assert json.loads(blob)["runs"][0]["items"][0]["question"].endswith("</script><b>")


def test_several_runs_first_is_current(tmp_path):
    v, a, lab_csv = files(tmp_path)
    v2 = write(tmp_path, "m3_run1.jsonl", [verdict("Q1", "missed")])
    data = build([v, v2], a, lab_csv, env={})
    assert [r["name"] for r in data["runs"]] == ["m2_run1", "m3_run1"]
    assert (
        data["runs"][1]["markerVersion"] == "m3"
        and data["runs"][1]["summary"]["wrong"] == 1
    )


def test_template_has_one_data_slot():
    """화면 틀(app.html)에 데이터 자리가 정확히 하나 (시안에서 다시 만들어도 깨지지 않게)"""
    from ui.dashboard import PLACEHOLDER, TEMPLATE

    assert TEMPLATE.read_text(encoding="utf-8").count(PLACEHOLDER) == 1


# ── 새 검사 화면 (#235) ──────────────────────────────────


def test_새_검사_봇_목록은_헤더_이름만_옮기고_값은_안_넣는다(tmp_path):
    from ui.dashboard import bot_options

    (tmp_path / "a.json").write_text(
        json.dumps(
            {
                "name": "bot-a",
                "version": "v1",
                "url": "http://localhost:8001/chat",
                "timeout_sec": 60,
                "headers": {"Authorization": "Bearer sk-진짜같은값", "X-Team": "t"},
            }
        ),
        encoding="utf-8",
    )
    (tmp_path / "깨진.json").write_text("{", encoding="utf-8")
    [b] = bot_options(tmp_path)
    assert (b["file"], b["name"], b["timeoutSec"]) == ("a.json", "bot-a", 60)
    assert b["headers"] == ["Authorization", "X-Team"]
    assert "sk-" not in json.dumps(b, ensure_ascii=False)


def test_새_검사_채점기는_marker_run과_같은_목록과_기본값():
    from ui.dashboard import setup_options

    s = setup_options()
    assert [j["name"] for j in s["judges"]] == ["m0", "m1", "m2"]
    assert s["defaultJudge"] == "m2" and s["llmJudges"] == ["m1", "m2"]
    assert s["model"] == "gpt-5.4-mini"
    assert all(b["path"].startswith("agent/connect/bots/") for b in s["bots"])


# ── 검사 시작 (#237): 창 뒤에서 marker run을 돌리고 결과를 더한다. 봇은 가짜, 채점은 m0 ──


def _runner_files(tmp_path, url):
    from ui.dashboard import CheckRunner

    bots = tmp_path / "bots"
    bots.mkdir()
    (bots / "fake.json").write_text(
        json.dumps({"name": "fake", "version": "v1", "url": url}), encoding="utf-8"
    )
    q = tmp_path / "q.jsonl"
    q.write_text(
        json.dumps(
            {"id": "q1", "type": "short", "text": "기한은?", "gold_answer": "30일"},
            ensure_ascii=False,
        )
        + "\n",
        encoding="utf-8",
    )
    return CheckRunner(bots, tmp_path / "runs"), q


def test_검사_시작은_목록에_있는_봇과_아는_채점기만_받는다(tmp_path):
    runner, q = _runner_files(tmp_path, "http://127.0.0.1:9/chat")
    ok = {"bot": "0", "questions": str(q), "judge": "m0", "limit": ""}
    cmd, out = runner.command(ok)
    assert cmd[1:3] == ["-m", "pipeline.run"] and "--judge" in cmd and "m0" in cmd
    assert out.parent == tmp_path / "runs" and out.name.startswith("fake-v1-")
    for bad, msg in [
        ({**ok, "bot": "7"}, "봇을 골라"),
        ({**ok, "questions": ""}, "질문 파일을 적어"),
        ({**ok, "questions": str(tmp_path / "없음.jsonl")}, "질문 파일이 없어요"),
        ({**ok, "judge": "m9; rm -rf"}, "모르는 채점 방식"),
        ({**ok, "limit": "-1"}, "1 이상의 숫자"),
    ]:
        with pytest.raises(ValueError, match=msg):
            runner.command(bad)


def test_검사_시작부터_결과_더하기까지(tmp_path, fake_bot):
    import time

    from ui.dashboard import WindowApi

    bot = fake_bot([(200, {"answer": "기한은 30일이에요.", "sources": []})])
    runner, q = _runner_files(tmp_path, bot.url)
    api = WindowApi()
    api._runner = runner
    api._sources = {"verdicts": [], "answers": [], "labels": None}
    r = api.start_check({"bot": "0", "questions": str(q), "judge": "m0"})
    assert r["ok"], r
    for _ in range(300):
        st = api.check_status()
        if st["done"]:
            break
        time.sleep(0.1)
    assert st["done"] and st["code"] == 0 and st["hasResult"], st
    assert any("[3/3]" in line for line in st["lines"])
    data = api.reload_with_last()
    assert [x["name"] for x in data["runs"]] == [r["outDir"]]
    assert data["runs"][0]["markerVersion"] == "m0"
