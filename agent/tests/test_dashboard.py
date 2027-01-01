"""개발자 화면 (ui/dashboard.py, #213). 결과 파일만 읽어서 화면 데이터를 만든다. 값은 모두 지어낸 것."""

import json
import os
import re
import shutil
import subprocess
import sys
import threading
from pathlib import Path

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


def test_같은_봇을_두_번_돌려도_결과마다_자기_답이_보인다(tmp_path):
    runs = []
    for name, text, ms in (("run1", "첫 답", 1100), ("run2", "둘째 답", 3700)):
        d = tmp_path / name
        d.mkdir()
        v = write(d, "verdicts.jsonl", [verdict("Q1", "grounded")])
        a = {
            "questionId": "Q1",
            "botName": "bot-a",
            "botVersion": "v1",
            "question": "질문",
            "answer": text,
            "latency_ms": ms,
        }
        runs.append((v, write(d, "answers.jsonl", [a])))
    want = {"run1": ("첫 답", 1100), "run2": ("둘째 답", 3700)}
    for order in (runs, runs[::-1]):
        data = build([v for v, _ in order], [a for _, a in order])
        got = {
            r["name"]: (r["items"][0]["answer"], r["items"][0]["botLatencyMs"])
            for r in data["runs"]
        }
        assert got == want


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


def test_새_검사는_marker_run의_기본_채점기를_쓴다():
    from ui.dashboard import setup_options

    s = setup_options()
    # 고르는 칸은 없다 (#355). 이름은 예전 결과를 열 때 쓴다
    names = {j["name"]: j["label"] for j in s["judges"]}
    assert list(names) == ["m0", "m1", "m2"]
    assert names["m0"] == "규칙 채점" and names["m2"] == "AI 채점"
    assert s["defaultJudge"] == "m2"
    assert s["model"] == "gpt-5.4-mini"
    # 레포의 봇 + 내 PC에서 추가한 봇(맨 위 bots/, git에 안 올라감)
    assert all(
        b["path"].startswith(("agent/connect/bots/", "bots/")) for b in s["bots"]
    )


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
    # marker run과 같은 길(marker_cli)로 띄워야 설치본에서도 .env · 결과 폴더가 맞다 (#241)
    assert cmd[1:4] == ["-m", "marker_cli", "run"] and "--judge" in cmd and "m0" in cmd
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


def test_검사는_늘_최종_채점기로_하고_키가_없으면_봇에_묻기_전에_막는다(
    tmp_path, monkeypatch
):
    runner, q = _runner_files(tmp_path, "http://127.0.0.1:9/chat")
    opts = {"bot": "0", "questions": str(q)}
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    r = runner.start(opts)
    assert r["ok"] is False and "OpenAI 키를 먼저" in r["error"]
    assert runner.proc is None
    monkeypatch.setenv("OPENAI_API_KEY", KEY)
    cmd, _ = runner.command(opts)
    assert cmd[cmd.index("--judge") + 1] == "m2" and KEY not in cmd


def test_옵션에서_넣은_키는_env의_그_줄만_바꾼다(tmp_path, monkeypatch):
    from dotenv import dotenv_values
    from ui.dashboard import save_key

    monkeypatch.setenv("OPENAI_API_KEY", "")  # 끝나면 원래대로 돌리게 기록
    f, key = tmp_path / ".env", "sk-" + "Ab1_-" * 8
    assert save_key(f"  {key}\n", f) == {"ok": True}  # 없으면 만든다
    assert dotenv_values(f) == {"OPENAI_API_KEY": key}
    assert os.environ["OPENAI_API_KEY"] == key  # 창을 다시 안 열어도 된다
    f.write_bytes(
        "# 메모\r\nA=1\r\nOPENAI_API_KEY=\r\nB=가\r\nOPENAI_API_KEY=옛것".encode()
    )
    assert save_key(key, f)["ok"]
    assert (
        f.read_bytes().decode() == f"# 메모\r\nA=1\r\nOPENAI_API_KEY={key}\r\nB=가\r\n"
    )
    # 이상한 값은 안 쓰고, 오류에 값을 넣지 않는다. 줄을 더 끼워 넣을 수도 없다
    before = f.read_bytes()
    for bad in ["", None, "내비밀번호", "sk-짧음", key + "\nX=1", key + " #"]:
        r = save_key(bad, f)
        assert not r["ok"] and (not bad or bad not in r["error"])
    assert f.read_bytes() == before
    r = save_key(key, tmp_path / "없는폴더" / ".env")
    assert not r["ok"] and key not in r["error"]
    assert [p.name for p in tmp_path.iterdir()] == [".env"]  # 임시 파일이 안 남는다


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
    # 실시간 화면 (#247): 문항 수 · 받은 답 · 판정 · 들어온 판정 목록
    assert st["meta"]["total"] == 1 and st["meta"]["judge"] == "m0"
    assert (st["asked"], st["judged"]) == (1, 1)
    assert st["items"][0]["id"] == "q1" and st["items"][0]["verdict"]
    # 걸린 시간: 결과 폴더에 남고, 끝나자마자 읽은 결과에도 있다
    times = data["runs"][0]["times"]
    assert times["totalSeconds"] >= times["botSeconds"] >= 0
    assert st["elapsed"] == pytest.approx(times["totalSeconds"], abs=0.2)
    assert (runner.out_dir / "times.json").is_file()


# ── 설치본(uv tool install) 흉내 (#241): 부품 폴더가 marker_agent이면 기준은 지금 폴더 ──


def _installed(tmp_path):
    """설치본처럼: 부품은 site-packages/marker_agent, 사용자는 빈 폴더 work/에 있다."""
    from marker_cli import places

    agent = tmp_path / "site-packages" / "marker_agent"
    (agent / "connect" / "bots").mkdir(parents=True)
    (agent / "connect" / "bots" / "v1-예시.json").write_text(
        json.dumps({"name": "예시봇", "version": "v1", "url": "http://x/chat"}),
        encoding="utf-8",
    )
    work = tmp_path / "work"
    (work / "bots").mkdir(parents=True)
    (work / "bots" / "mine.json").write_text(
        json.dumps({"name": "내봇", "version": "v2", "url": "http://127.0.0.1:9/chat"}),
        encoding="utf-8",
    )
    (work / "q.jsonl").write_text(
        json.dumps({"id": "q1", "type": "short", "text": "?", "gold_answer": "1"})
        + "\n",
        encoding="utf-8",
    )
    return places(cwd=work, agent_dir=agent, in_repo=False), work, agent


def test_설치본이면_env_결과_폴더_기준이_지금_폴더(tmp_path):
    here, work, agent = _installed(tmp_path)
    assert (here.base, here.env_file, here.runs_dir) == (
        work,
        work / ".env",
        work / "data" / "runs",
    )
    assert here.command == "marker"


def test_레포면_기준이_레포_맨_위(tmp_path):
    from marker_cli import places

    here = places(cwd=tmp_path, agent_dir=tmp_path / "repo" / "agent", in_repo=True)
    assert here.base == tmp_path / "repo" and here.command == "uv run marker"
    assert here.bot_dirs == (
        (tmp_path / "repo" / "agent" / "connect" / "bots", False),
        (tmp_path / "repo" / "bots", False),
    )


def test_설치본_봇_목록은_내_봇_먼저_예시는_뒤에_예시로(tmp_path):
    from ui.dashboard import bot_options

    here, work, agent = _installed(tmp_path)
    bots = bot_options(here.bot_dirs, here.base)
    assert [(b["name"], b["example"]) for b in bots] == [
        ("내봇", False),
        ("예시봇", True),
    ]
    assert bots[0]["path"] == "bots/mine.json"


def test_설치본_검사_시작은_지금_폴더_기준_질문_경로로_marker_cli를_띄운다(tmp_path):
    from ui.dashboard import CheckRunner

    here, work, agent = _installed(tmp_path)
    runner = CheckRunner(here.bot_dirs, here=here)
    cmd, out = runner.command({"bot": "0", "questions": "q.jsonl", "judge": "m0"})
    assert cmd[1:4] == ["-m", "marker_cli", "run"]
    assert cmd[cmd.index("--questions") + 1] == str(work / "q.jsonl")
    assert cmd[cmd.index("--bot") + 1] == str(work / "bots" / "mine.json")
    assert out.parent == work / "data" / "runs"
    with pytest.raises(ValueError, match="질문 파일이 없어요"):
        runner.command({"bot": "0", "questions": "없음.jsonl", "judge": "m0"})


def test_설치본_키_상태는_지금_폴더의_env를_본다(tmp_path, monkeypatch):
    import ui.dashboard as d

    here, work, agent = _installed(tmp_path)
    (work / ".env").write_text("OPENAI_API_KEY=아무글자\n", encoding="utf-8")
    monkeypatch.setenv("OPENAI_API_KEY", "")  # 끝나면 원래대로 돌리게 기록
    monkeypatch.delenv("OPENAI_API_KEY")
    monkeypatch.setattr(d, "_places", lambda: here)
    v = tmp_path / "v.jsonl"
    v.write_text(json.dumps(verdict("q1", "correct")) + "\n", encoding="utf-8")
    out = work / "dash.html"
    assert d.main([str(v), "--out", str(out)]) == 0
    html = out.read_text(encoding="utf-8")
    assert '"OPENAI_API_KEY": true' in html and '"command": "marker"' in html
    assert "아무글자" not in html


def test_비교_화면은_연결됐고_시안의_예시_검사_이름은_없다():
    """비교(#243)는 실제 결과로 그린다. TODO(아직 연결 안 됨) 목록에서 빠지고, 시안의 r-1204-v1 등은 안 남는다."""
    from ui.dashboard import TEMPLATE

    html = TEMPLATE.read_text(encoding="utf-8")
    todo = re.search(r"const TODO=new Set\(\[(.*?)\]\)", html).group(1)
    assert '"compare"' not in todo
    assert (
        "function compareView()" in html and 'if(key==="compare")compareView()' in html
    )
    section = re.search(
        r'<section class="wrap" id="v-compare".*?</section>', html, re.S
    )
    assert "r-1204-v1" not in section.group(0)


# ── 시험지 (#245): data/ 아래 질문 파일만 읽는다 ──


def _jl(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows),
        encoding="utf-8",
    )


def test_시험지는_data_아래_질문_파일만_열쇠의_종류와_함께(tmp_path):
    from ui.dashboard import question_sets

    d = tmp_path / "data"
    _jl(
        d / "pub" / "공공_튜닝40.jsonl",
        [
            {
                "id": "p1",
                "text": "문 여는 시간은?",
                "gold_answer": "9시",
                "gold_source": "a.pdf",
                "gold_pages": [4],
                "goldFacts": [
                    {"text": "9시", "required": True},
                    {"text": "주말 10시", "required": False},
                ],
            },
            {"id": "p2", "text": "주차장은?", "gold_answer": ""},
        ],
    )
    _jl(
        d / "pub" / "공공_열쇠40.jsonl",
        [
            {"id": "p1", "type": "short", "kind": "보통"},
            {"id": "p2", "type": "trap", "kind": "함정"},
        ],
    )
    _jl(d / "runs" / "r1" / "answers.jsonl", [{"id": "x", "question": "결과 폴더"}])
    _jl(d / "other" / "fin.jsonl", [{"qid": "f1", "question": "id 칸이 없음"}])
    _jl(d / "korag.jsonl", [{"id": "k1", "question": {"content": "글자가 아님"}}])
    (d / "broken.jsonl").write_text(
        '{"id": "b1", "text": "ok"}\n{깨짐\n', encoding="utf-8"
    )

    [s] = question_sets(tmp_path)
    assert (s["name"], s["path"], s["n"], s["truncated"]) == (
        "공공_튜닝40",
        "data/pub/공공_튜닝40.jsonl",
        2,
        False,
    )
    p1, p2 = s["rows"]
    assert (p1["type"], p1["kind"], p1["gold"], p1["source"], p1["pages"]) == (
        "short",
        "보통",
        "9시",
        "a.pdf",
        [4],
    )
    assert p1["facts"] == [["9시", True], ["주말 10시", False]]
    assert (p2["type"], p2["gold"], p2["facts"]) == ("trap", "", [])


def test_시험지는_문항이_많으면_앞부분만(tmp_path, monkeypatch):
    import ui.dashboard as d

    monkeypatch.setattr(d, "QSET_ROWS", 2)
    _jl(tmp_path / "data" / "q.jsonl", [{"id": i, "text": f"q{i}"} for i in range(5)])
    [s] = d.question_sets(tmp_path)
    assert (s["n"], s["truncated"], len(s["rows"])) == (5, True, 2)


def test_시험지_화면은_연결됐다():
    from ui.dashboard import TEMPLATE

    html = TEMPLATE.read_text(encoding="utf-8")
    todo = re.search(r"const TODO=new Set\(\[(.*?)\]\)", html).group(1)
    assert '"questions"' not in todo
    assert "finance-auto-1" not in html and "DATA.questionSets" in html
    # 긴 글은 줄을 누르면 창으로 전부 보인다. id가 겹치면 엉뚱한 칸이 열린다
    ids = re.findall(r' id="([^"$]+)"', html)
    assert ids.count("qwin") == 1 and len(ids) == len(set(ids))


# ── 실시간 (#247) ──


def test_실시간_진행은_끝까지_쓴_줄만_센다(tmp_path):
    from ui.dashboard import CheckRunner

    runner = CheckRunner(tmp_path, tmp_path / "runs")
    out = tmp_path / "runs" / "r1"
    out.mkdir(parents=True)
    runner.out_dir = out
    a = {
        "questionId": "q1",
        "botName": "bot-a",
        "botVersion": "v1",
        "question": "기한은?",
        "answer": "30일",
    }
    _jl(out / "answers.jsonl", [a, {**a, "questionId": "q2"}])
    v = verdict("q1", "grounded", judge="rule")
    # 두 번째 판정은 쓰는 중(줄바꿈 전)이라 아직 안 셈
    (out / "verdicts.jsonl").write_text(
        json.dumps(v, ensure_ascii=False) + "\n" + '{"questionId": "q2", "verd',
        encoding="utf-8",
    )
    st = runner.status()
    assert (st["asked"], st["judged"]) == (2, 1)
    assert st["items"][0]["answer"] == "30일" and st["running"] is False
    # 판정이 아직 없는 답도 피드에 나온다 (질문 · 답은 보이고 "채점 중")
    assert [x["judged"] for x in st["items"]] == [True, False]
    assert st["items"][1]["verdict"] is None and "sources" not in st["items"][1]


def test_실시간은_문항마다_판정이_들어오고_지금_묻는_질문을_보여_준다(
    tmp_path, fake_bot
):
    import time

    ok = (200, {"answer": "30일", "sources": []})
    bot = fake_bot([ok, (200, {"answer": "30일", "sources": []}, {"delay": 3})])
    runner, q = _runner_files(tmp_path, bot.url)
    rows = [{"id": f"q{i}", "text": f"기한{i}?", "gold_answer": "30일"} for i in (1, 2)]
    _jl(q, rows)
    assert runner.start({"bot": "0", "questions": str(q), "judge": "m0"})["ok"]
    for _ in range(200):
        st = runner.status()
        if st["judged"]:
            break
        time.sleep(0.05)
    # 두 번째 답을 기다리는 동안 첫 문항 판정이 이미 나와 있다
    assert st["running"] and (st["asked"], st["judged"]) == (1, 1)
    assert st["items"][0]["verdict"] == "grounded"
    assert st["current"] == {"id": "q2", "question": "기한2?"}
    assert 0 <= st["currentSeconds"] <= st["elapsed"]  # 묻는 중에도 시간이 올라간다
    runner.stop()
    runner.proc.wait(5)
    assert runner.status()["current"] is None


def test_걸린_시간은_봇_채점_그_밖으로_나뉜다(tmp_path):
    from datetime import datetime

    from ui.dashboard import read_times, times_of

    _jl(tmp_path / "answers.jsonl", [{"latency_ms": 48000}, {"latency_ms": None}])
    _jl(tmp_path / "verdicts.jsonl", [{"m1": {"seconds": 2.0}}, {}])
    got = times_of(tmp_path, datetime.now(), 60.0)
    assert (got["botSeconds"], got["judgeSeconds"], got["otherSeconds"]) == (48, 2, 10)
    assert read_times(tmp_path) is None  # 예전 결과처럼 파일이 없으면 안 보인다
    (tmp_path / "times.json").write_text("깨짐", encoding="utf-8")
    assert read_times(tmp_path) is None


def test_실시간_멈추기(tmp_path, fake_bot):
    import time

    bot = fake_bot([(200, {"answer": "늦은 답", "sources": []}, {"delay": 3})])
    runner, q = _runner_files(tmp_path, bot.url)
    assert runner.stop()["ok"] is False  # 돌고 있는 검사가 없으면
    assert runner.start({"bot": "0", "questions": str(q), "judge": "m0"})["ok"]
    assert runner.stop()["ok"] is True
    for _ in range(100):
        if runner.status()["done"]:
            break
        time.sleep(0.05)
    st = runner.status()
    assert st["done"] and st["code"] != 0 and not st["hasResult"]
    assert "멈췄어요" in st["lines"][-1]


def test_실시간_화면은_연결됐고_가짜_시뮬레이션은_없다():
    from ui.dashboard import TEMPLATE

    html = TEMPLATE.read_text(encoding="utf-8")
    todo = re.search(r"const TODO=new Set\(\[(.*?)\]\)", html).group(1)
    assert '"live"' not in todo
    assert "function liveDraw(" in html and "timer=setInterval(step" not in html
    # 끝나도 저절로 결과로 넘어가지 않고 버튼만
    assert 'location.hash="results";route()},800' not in html and 'id="lvGo"' in html
    assert "r-1205-v1" not in re.search(
        r'<section class="wrap" id="v-live".*?</section>', html, re.S
    ).group(0)


# ── 직접 묻기 (#249): 가짜 봇에 실제로 묻는다. 시험지에 같은 질문이 있으면 m0 채점 ──


def _ask_setup(tmp_path, url):
    bots = tmp_path / "bots"
    bots.mkdir()
    (bots / "fake.json").write_text(
        json.dumps({"name": "fake", "version": "v1", "url": url}), encoding="utf-8"
    )
    _jl(
        tmp_path / "data" / "q.jsonl",
        [
            {
                "id": "q1",
                "type": "short",
                "text": "기한은 며칠이에요?",
                "gold_answer": "30일",
            }
        ],
    )
    return bots


def test_직접_묻기_시험지에_있는_질문은_m0로_채점(tmp_path, fake_bot):
    from ui.dashboard import ask_once

    bot = fake_bot([(200, {"answer": "기한은 30일이에요.", "sources": []})])
    bots = _ask_setup(tmp_path, bot.url)
    r = ask_once(
        {"bot": "0", "question": "  기한은   며칠이에요? "},
        bots_dir=bots,
        base=tmp_path,
        env={},
    )
    assert r["ok"] and r["answer"] == "기한은 30일이에요."
    assert (r["questionId"], r["gold"], r["setPath"]) == ("q1", "30일", "data/q.jsonl")
    assert r["verdict"] == "grounded"
    assert bot.requests  # 봇에 실제로 물음


def test_직접_묻기_함정_이유는_채점에_안_쓰고_화면에는_보인다(tmp_path, fake_bot):
    from ui.dashboard import ask_once

    reason = "문서에 나와 있지 않아요. 자료에는 평일 배송비 3,000원만 있어요."
    bot = fake_bot([(200, {"answer": "주말 배송비는 3,000원이에요.", "sources": []})])
    bots = _ask_setup(tmp_path, bot.url)
    q = {"id": "t1", "type": "trap", "text": "주말 배송비는?", "gold_answer": reason}
    _jl(tmp_path / "data" / "q.jsonl", [q])
    r = ask_once(
        {"bot": "0", "question": "주말 배송비는?"}, bots_dir=bots, base=tmp_path, env={}
    )
    assert r["verdict"] == "hallucination" and r["gold"] == reason


def test_직접_묻기_시험지에_없는_질문은_답만(tmp_path, fake_bot):
    from ui.dashboard import ask_once

    bot = fake_bot([(200, {"answer": "모르겠어요", "sources": []})])
    bots = _ask_setup(tmp_path, bot.url)
    r = ask_once(
        {"bot": "0", "question": "주차장은?"}, bots_dir=bots, base=tmp_path, env={}
    )
    assert r["ok"] and r["verdict"] is None and "정답이 없어서" in r["reason"]


def test_직접_묻기_오류(tmp_path, fake_bot):
    from ui.dashboard import ask_once

    bot = fake_bot([(401, {"error": "bad key"})])
    bots = _ask_setup(tmp_path, bot.url)
    assert (
        ask_once({"bot": "0", "question": ""}, bots_dir=bots, base=tmp_path)["error"]
        == "질문을 적어 주세요"
    )
    assert (
        ask_once({"bot": "9", "question": "?"}, bots_dir=bots, base=tmp_path)["error"]
        == "봇을 골라 주세요"
    )
    r = ask_once({"bot": "0", "question": "?"}, bots_dir=bots, base=tmp_path, env={})
    assert r["ok"] is False and r["error"].startswith("봇이 답하지 못했어요")


def test_직접_묻기_연결_오류는_쉬운_말과_자세히로(tmp_path):
    import socket

    from connect.http_bot import BotGaveUpError, ask
    from ui.dashboard import ask_once

    with socket.socket() as s:  # 닫은 포트 = 꺼진 봇
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    bots = _ask_setup(tmp_path, f"http://127.0.0.1:{port}/chat")

    def once(asker):
        return ask_once(
            {"bot": "0", "question": "?"},
            bots_dir=bots,
            base=tmp_path,
            env={},
            asker=asker,
        )

    r = once(lambda bot, text, env: ask(bot, text, sleep=lambda s: None, env=env))
    assert r["ok"] is False and r["error"].startswith("봇에 연결할 수 없어요")
    assert "URLError" not in r["error"] and "URLError" in r["detail"]

    def slow(bot, text, env):
        raise BotGaveUpError(3, "TimeoutError: timed out")

    assert "시간 안에" in once(slow)["error"]


def test_직접_묻기_화면은_연결됐다():
    from ui.dashboard import TEMPLATE

    html = TEMPLATE.read_text(encoding="utf-8")
    todo = re.search(r"const TODO=new Set\(\[(.*?)\]\)", html).group(1)
    assert todo == ""  # 문서까지 모든 메뉴가 연결됐다
    assert "ask_bot(" in html and "bot v1-finance · judge m1" not in html
    # 예시 질문은 입력칸만 채운다. 묻는 건 "봇에게 묻기"
    sugg = re.search(r'\$\("sugg"\)\.addEventListener\("click".*', html).group(0)
    assert "requestSubmit" not in sugg


# ── 화면을 옮기는 버튼 (12/18): 거르기 칩 사이에 섞이지 않고, 이름에 →가 있다 ──


def test_화면을_옮기는_버튼은_어디로_가는지_보인다():
    from ui.dashboard import TEMPLATE

    html = TEMPLATE.read_text(encoding="utf-8")
    sheet = re.search(r'id="v-questions".*?</section>', html, re.S).group(0)
    title, body = sheet.split('<div class="qsgrid">')
    assert 'id="qsAdd">시험지 추가<' in title and "qsAdd" not in body
    assert "새 검사에서 열기" not in html
    for label in re.findall(r'<a class="btn"[^>]*href="#\w+"[^>]*>(.*?)</a>', html):
        assert label.endswith("→"), label


# ── 질문 파일 고르기 (12/18): csv도 읽고, 파일 찾기로 고른 파일은 짧은 경로로 ──


def test_csv_질문_파일도_시험지와_검사에_쓴다(tmp_path):
    from ui.dashboard import question_sets

    data = tmp_path / "data"
    data.mkdir()
    f = data / "q.csv"
    # 한국어 엑셀에서 저장한 모양 (cp949), id 칸이 없으면 q1부터
    f.write_bytes('text,gold_answer,gold_pages\n기한은?,30일,"3, 4"\n'.encode("cp949"))
    (data / "labels.csv").write_text("id,version,label\nq1,v1,정답\n", encoding="utf-8")
    [s] = question_sets(tmp_path)  # 라벨 csv는 질문 파일이 아니라 빠진다
    assert (s["path"], s["n"]) == ("data/q.csv", 1)
    assert (s["rows"][0]["id"], s["rows"][0]["pages"]) == ("q1", [3, 4])


def _sheet(f, *rows, bom=False):
    text = "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows)
    f.write_text(text, encoding="utf-8-sig" if bom else "utf-8")
    return f


def test_시험지_추가는_복사해서_맨_위에_올리고_덮어쓰지_않는다(tmp_path):
    from ui.dashboard import add_questions, question_sets

    base, out = tmp_path / "base", tmp_path / "밖"
    (base / "data").mkdir(parents=True)
    out.mkdir()
    _sheet(base / "data" / "가.jsonl", {"id": "1", "text": "옛 질문"})
    # 메모장이 붙이는 BOM은 빼고 복사한다 (검사가 못 읽어서)
    new = _sheet(out / "나.jsonl", {"id": "1", "text": "새 질문"}, bom=True)
    r = add_questions(new, base)
    assert (r["ok"], r["path"], r["same"]) == (True, "data/questions/나.jsonl", False)
    assert [s["name"] for s in r["sets"]] == ["나", "가"]
    assert (base / r["path"]).read_bytes()[:1] == b"{" and new.exists()
    # 똑같은 파일을 또 넣으면 있는 것을 고른다. 이미 data/ 안에 있는 파일도 복사하지 않는다
    assert add_questions(new, base)["same"] is True
    r = add_questions(base / "data" / "가.jsonl", base)
    assert (r["path"], r["same"], r["sets"][0]["name"]) == ("data/가.jsonl", True, "가")
    # 이름만 같은 다른 시험지: 묻고, 좋다고 하면 새 이름으로. 원래 것은 그대로
    other = _sheet(out / "가.jsonl", {"id": "9", "text": "다른 질문"})
    r = add_questions(other, base)
    assert r == {"ok": False, "clash": {"name": "가", "as": "가-2"}}
    r = add_questions(other, base, rename=True)
    assert r["path"] == "data/questions/가-2.jsonl"
    sets = {s["name"]: s["rows"][0]["text"] for s in question_sets(base)}
    assert sets == {"가-2": "다른 질문", "가": "옛 질문", "나": "새 질문"}


def test_시험지_형식이_틀리면_몇_번째_줄이_왜인지_알려_준다(tmp_path):
    from ui.dashboard import add_questions

    f = tmp_path / "틀림.jsonl"
    ok = '{"id": "1", "text": "질문"}\n'
    lines = [ok, "{id: 2}\n", "\n", '{"text": "번호 없음"}\n', '{"id": "3"}\n', ok]
    f.write_text("".join(lines), encoding="utf-8")
    r = add_questions(f, tmp_path)
    assert not r["ok"] and not (tmp_path / "data").exists()
    assert [x.split(":")[0] for x in r["lines"][:3]] == [
        "2번째 줄",
        "4번째 줄",
        "5번째 줄",
    ]
    assert r["lines"][3] == "이런 줄이 1개 더 있어요"  # 1번째 줄과 번호가 같은 6번째 줄
    f = tmp_path / "표.csv"
    f.write_bytes('text,gold_answer\n"두 줄\n질문",답\n,답만\n'.encode("cp949"))
    assert add_questions(f, tmp_path)["lines"] == ["4번째 줄: 질문(text)이 없어요"]
    f.write_text("물음,정답\n가,나\n", encoding="utf-8")
    assert "칸 이름에 질문이 없어요" in add_questions(f, tmp_path)["lines"][0]
    f.write_text("", encoding="utf-8")
    assert not add_questions(f, tmp_path)["ok"]


def test_직접_쓴_질문은_새_시험지로_저장하거나_뒤에_더한다(tmp_path):
    from connect.run_ask import load_questions
    from ui.dashboard import write_questions

    d = tmp_path / "data"
    d.mkdir()
    (d / "안내.pdf").write_bytes(b"%PDF-")
    row = {
        "text": " 얼마예요? ",
        "gold": "300원",
        "source": "안내.pdf",
        "pages": [3, 4],
    }
    r = write_questions("", "내 질문", [row, {"text": "둘", "gold": "2"}], tmp_path)
    assert (r["ok"], r["path"]) == (True, "data/questions/내 질문.jsonl")
    got = load_questions(tmp_path / r["path"])  # 검사가 읽는 그대로
    assert [x["id"] for x in got] == ["q1", "q2"]
    assert got[0] == {
        "id": "q1",
        "text": "얼마예요?",
        "gold_answer": "300원",
        "gold_source": "안내.pdf",
        "gold_pages": [3, 4],
        "sourceChunkId": None,
    }
    assert (r["sets"][0]["name"], r["sets"][0]["n"]) == ("내 질문", 2)
    # 있는 시험지: 원래 줄은 그대로, 번호는 이어서, 고치기 전 파일은 따로 남는다
    f = d / "원래.jsonl"
    before = '{"id": "T-09",  "text": "하나"}\r\n{"id": "T-02", "text": "둘"}'.encode()
    f.write_bytes(before)
    r = write_questions("data/원래.jsonl", "", [{"text": "셋", "gold": "3"}], tmp_path)
    assert r["ok"] and f.read_bytes().startswith(before + b"\n")
    assert [x["id"] for x in load_questions(f)] == ["T-09", "T-02", "T-10"]
    [keep] = (d / "questions" / ".backup").iterdir()
    assert keep.read_bytes() == before and len(r["sets"]) == 2


def test_직접_쓴_질문이_틀리면_아무_파일도_안_바뀐다(tmp_path):
    from ui.dashboard import write_questions

    d = tmp_path / "data"
    d.mkdir()
    f = _sheet(d / "원래.jsonl", {"id": "1", "text": "하나"})
    (d / "표.csv").write_text("text\n가\n", encoding="utf-8")
    ok, before = {"text": "질문", "gold": "답"}, sorted(d.rglob("*"))
    raw = f.read_bytes()
    for path, name, rows in [
        ("", "", [ok]),
        ("", "../밖", [ok]),
        ("", "CON", [ok]),
        ("", "원래", [ok]),
        ("", "새것", []),
        ("", "새것", [{"text": "질문", "gold": " "}]),
        ("", "새것", [ok, ok]),
        ("", "새것", [{**ok, "source": "없는 문서.pdf"}]),
        ("", "새것", [{**ok, "pages": [3]}]),
        ("data/원래.jsonl", "", [{"text": "하나", "gold": "1"}]),
        ("data/표.csv", "", [ok]),
        ("../밖.jsonl", "", [ok]),
    ]:
        r = write_questions(path, name, rows, tmp_path)
        assert not r["ok"] and r["error"], (path, name, rows)
    assert sorted(d.rglob("*")) == before and f.read_bytes() == raw


def test_시험지_추가를_취소하면_아무것도_안_바뀐다(tmp_path, monkeypatch):
    import sys
    import types
    from dataclasses import replace

    from ui.dashboard import WindowApi

    fake = types.SimpleNamespace(FileDialog=types.SimpleNamespace(OPEN=10))
    monkeypatch.setitem(sys.modules, "webview", fake)
    runner, _ = _runner_files(tmp_path, "http://127.0.0.1:9/chat")
    api = WindowApi()
    runner.here = replace(runner.here, base=tmp_path)  # 진짜 data/에 쓰지 않게
    api._runner = runner
    got = {"files": None}
    api._window = types.SimpleNamespace(create_file_dialog=lambda *a, **k: got["files"])
    assert api.add_questions() is None and api.add_questions(True) is None
    out = tmp_path / "밖"
    out.mkdir()
    got["files"] = (str(_sheet(out / "새.jsonl", {"id": "1", "text": "질문"})),)
    r = api.add_questions()
    assert r["ok"] and r["sets"][0]["path"] == r["path"] == "data/questions/새.jsonl"


@pytest.mark.skipif(not shutil.which("node"), reason="node가 없음")
def test_화면_스크립트는_문법이_맞다(tmp_path):
    """한 글자만 틀려도 화면 전체가 비어서, 시안을 고쳐 붙인 스크립트를 node로 검사한다."""
    from ui.dashboard import TEMPLATE

    html = TEMPLATE.read_text(encoding="utf-8")
    for i, js in enumerate(re.findall(r"<script>(.*?)</script>", html, re.S)):
        f = tmp_path / f"s{i}.js"
        f.write_text(js, encoding="utf-8")
        r = subprocess.run(["node", "--check", str(f)], capture_output=True)
        assert r.returncode == 0, r.stderr.decode("utf-8", "replace")[:500]


def test_비교는_봇_이름이_같아도_버전이_다르면_다른_봇으로_본다(tmp_path):
    from ui.dashboard import build

    files = []
    for v in ("v1", "v2"):
        row = {**verdict("q1", "grounded"), "botName": "연습봇", "botVersion": v}
        _jl(tmp_path / v / "verdicts.jsonl", [row])
        files.append(tmp_path / v / "verdicts.jsonl")
    assert [r["botVersions"] for r in build(files)["runs"]] == [
        ["연습봇 v1"],
        ["연습봇 v2"],
    ]


# ── 문서: data/ 아래 PDF를 쪽마다 읽는다 (키 · LLM 없이) ──
def test_문서_목록은_data_아래_PDF만이고_결과_폴더는_뺀다(tmp_path):
    from ui.dashboard import document_files

    for rel in ("data/docs/안내.pdf", "data/runs/a/x.pdf", "data/q.txt", "밖.pdf"):
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_bytes(b"x")
    assert [d["path"] for d in document_files(tmp_path)] == ["data/docs/안내.pdf"]


def _pdf(path, texts):
    """쪽마다 영어 한 줄이 있는 PDF."""
    from pypdf import PdfWriter
    from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

    w = PdfWriter()
    font = DictionaryObject(
        {
            NameObject("/Type"): NameObject("/Font"),
            NameObject("/Subtype"): NameObject("/Type1"),
            NameObject("/BaseFont"): NameObject("/Helvetica"),
        }
    )
    for text in texts:
        page, body = w.add_blank_page(300, 200), DecodedStreamObject()
        body.set_data(f"BT /F1 12 Tf 20 100 Td ({text}) Tj ET".encode())
        page[NameObject("/Contents")] = w._add_object(body)
        page[NameObject("/Resources")] = DictionaryObject(
            {NameObject("/Font"): DictionaryObject({NameObject("/F1"): font})}
        )
    w.write(path)


def test_문서_읽기는_쪽마다_글과_OCR_표시를_주고_목록_밖은_안_연다(tmp_path):
    from pypdf import PdfWriter
    from ui.dashboard import read_document

    (tmp_path / "data").mkdir()
    w = PdfWriter()
    w.add_blank_page(200, 200)
    w.add_blank_page(200, 200)
    w.write(tmp_path / "data" / "빈쪽.pdf")
    w.write(tmp_path / "밖.pdf")
    (tmp_path / "data" / "깨짐.pdf").write_bytes(b"not a pdf")

    got = read_document("data/빈쪽.pdf", tmp_path)
    assert (got["n"], got["wait"]) == (2, False)
    assert [p["page"] for p in got["hard"]] == [1, 2]
    assert "글자 층 없음" in got["hard"][0]["why"]
    assert "열지 못했어요" in read_document("data/깨짐.pdf", tmp_path)["error"]
    for bad in ("밖.pdf", "data/../밖.pdf", "data/없음.pdf"):
        assert "없는 문서" in read_document(bad, tmp_path)["error"]


def test_큰_문서는_다_읽기_전에도_고른_쪽을_주고_찾기는_다_읽은_뒤에_한다(
    tmp_path, monkeypatch
):
    import threading
    import time

    from ui import dashboard as d

    (tmp_path / "data").mkdir()
    _pdf(tmp_path / "data" / "큰.pdf", [f"page {i} Body" for i in range(1, 8)])
    monkeypatch.setattr(d, "BIG_DOC", 3)
    gate, real = threading.Event(), d._read_big
    monkeypatch.setattr(d, "_read_big", lambda f, rec: (gate.wait(20), real(f, rec)))
    path = "data/큰.pdf"
    assert d.read_document(path, tmp_path) == {"n": 7, "wait": True, "hard": []}
    assert d.document_text(path, 6, tmp_path) == {"text": "page 6 Body"}
    assert d.document_rows(path, [2, 99], "", tmp_path)["rows"] == {2: "page 2 Body"}
    assert d.document_find(path, "body", tmp_path) == {"wait": True}
    gate.set()
    end = time.time() + 60
    while (got := d.read_document(path, tmp_path)).get("wait"):
        assert time.time() < end
        time.sleep(0.05)
    assert got["n"] == 7 and "error" not in got
    assert d.document_find(path, "page 6 body", tmp_path) == {"pages": [6]}
    assert d.document_text(path, 6, tmp_path) == {"text": "page 6 Body"}


def test_문서_추가는_data에_복사하고_있는_문서는_덮어쓰지_않는다(tmp_path):
    from ui.dashboard import add_documents

    base, out = tmp_path / "기준", tmp_path / "밖"
    (base / "data" / "rag").mkdir(parents=True)
    out.mkdir()
    old = base / "data" / "rag" / "약관.pdf"
    old.write_bytes(b"%PDF-1.4 old")
    (out / "새 문서.pdf").write_bytes(b"%PDF-1.4 new")
    (out / "가짜.pdf").write_bytes(b"not a pdf")
    (out / "약관.PDF").write_bytes(b"%PDF-1.4 other")

    r = add_documents([out / n for n in ("새 문서.pdf", "가짜.pdf", "약관.PDF")], base)
    assert r["added"] == ["data/새 문서.pdf"]
    assert [e["name"] for e in r["errors"]] == ["가짜.pdf", "약관.PDF"]
    assert "PDF 파일이 아니" in r["errors"][0]["error"]
    assert "이름이 같은 다른 문서" in r["errors"][1]["error"]
    assert old.read_bytes() == b"%PDF-1.4 old"
    assert (base / "data" / "새 문서.pdf").read_bytes() == b"%PDF-1.4 new"
    assert (out / "새 문서.pdf").exists()  # 원본은 그대로
    assert "data/새 문서.pdf" in [d["path"] for d in r["documents"]]

    # 고른 봇의 문서로 적어 둔다. 이미 있던 문서도 그 봇에 붙는다
    add_documents([out / "새 문서.pdf"], base, "봇A")
    r = add_documents([out / "새 문서.pdf"], base, "봇B")
    assert {d["path"]: d.get("bots") for d in r["documents"]} == {
        "data/rag/약관.pdf": None,
        "data/새 문서.pdf": ["봇A", "봇B"],
    }

    again = add_documents([out / "새 문서.pdf", out / "없음.pdf"], base)
    assert again["same"] == [{"name": "새 문서.pdf", "path": "data/새 문서.pdf"}]
    assert again["added"] == [] and again["errors"][0]["name"] == "없음.pdf"


def test_봇마다_폴더를_연결하면_복사_없이_보이고_새_PDF도_나온다(tmp_path, monkeypatch):
    from ui import dashboard as d

    base, far = tmp_path / "marker", tmp_path / "내 문서"
    (base / "data").mkdir(parents=True)
    (far / "안").mkdir(parents=True)
    (far / ".숨김").mkdir()
    _pdf(base / "data" / "가.pdf", ["mine"])
    _pdf(far / "안" / "나.pdf", ["two"])
    _pdf(far / ".숨김" / "다.pdf", ["x"])
    (far / "메모.txt").write_text("x", encoding="utf-8")
    kept = sorted(far.rglob("*"))

    def names(r):
        return [(x["name"], x["dir"], x.get("bots")) for x in r["documents"]]

    mine, two = ("가", "data", None), ("나", "내 문서/안", ["봇A"])
    r = d.link_folder("봇A", str(far), base)
    assert names(r) == [mine, two]
    assert (r["folders"]["봇A"]["n"], r["folders"]["봇A"]["gone"]) == (1, False)
    path = r["documents"][1]["path"]
    assert d.read_document(path, base)["n"] == 1  # 복사 없이 바로 읽는다
    assert d.document_text(path, 1, base) == {"text": "two"}
    # 두 봇이 같은 폴더를 써도 문서는 한 번만
    r = d.link_folder("봇B", str(far), base)
    assert names(r)[1] == ("나", "내 문서/안", ["봇A", "봇B"])
    r = d.link_folder("봇B", None, base)
    assert names(r) == [mine, two] and set(r["folders"]) == {"봇A"}
    # 그대로면 목록을 다시 안 보낸다
    assert d.linked_documents(r["sig"], "봇A", base)["documents"] is None
    _pdf(far / "안" / "가.pdf", ["other"])  # 새 PDF · data/에 있는 것과 이름이 같다
    d._LINKED.clear()  # 창을 다시 연 것처럼
    r = d.linked_documents(r["sig"], None, base)
    assert names(r) == [mine, ("가", "내 문서/안", ["봇A"]), two]
    # 폴더가 없어져도 연결은 남고, 돌아오면 다시 보인다
    far.rename(tmp_path / "옮김")
    assert "옮겨졌어요" in d.read_document(path, base)["error"]
    r = d.linked_documents(r["sig"], "봇A", base)
    assert r["folders"]["봇A"]["gone"] and names(r) == [mine]
    (tmp_path / "옮김").rename(far)
    assert len(d.linked_documents("", "봇A", base)["documents"]) == 3
    monkeypatch.setattr(d, "LINK_MAX", 1)  # 너무 많으면 멈추고 알린다
    got = d.linked_documents("", None, base)["folders"]["봇A"]
    assert (got["n"], got["more"]) == (1, True)
    r = d.link_folder("봇A", None, base)
    assert r["folders"] == {} and names(r) == [mine]
    assert sorted(far.rglob("*")) == sorted([*kept, far / "안" / "가.pdf"])
    assert (
        "찾을 수 없어요" in d.link_folder("봇A", str(tmp_path / "없음"), base)["error"]
    )


def test_문서_추가를_취소하면_아무것도_안_바뀐다(tmp_path, monkeypatch):
    import sys
    import types

    from ui.dashboard import WindowApi

    fake = types.SimpleNamespace(FileDialog=types.SimpleNamespace(OPEN=10))
    monkeypatch.setitem(sys.modules, "webview", fake)
    api = WindowApi()
    api._runner = types.SimpleNamespace(here=types.SimpleNamespace(base=tmp_path))
    f = tmp_path / "밖.pdf"
    f.write_bytes(b"%PDF-1.4")
    got = {"files": None}
    api._window = types.SimpleNamespace(create_file_dialog=lambda *a, **k: got["files"])
    assert api.add_documents() is None and not (tmp_path / "data").exists()
    got["files"] = (str(f),)
    assert api.add_documents()["added"] == ["data/밖.pdf"]


# ── 결과 문항 줄: 진짜 브라우저로 그려서 긴 글에 깨지는지 본다 ──
def _chrome():
    names = ("google-chrome", "chromium", "chromium-browser", "chrome")
    paths = (
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    )
    return next(
        (x for x in (*map(shutil.which, names), *paths) if x and Path(x).exists()), None
    )


MEASURE = """<script>addEventListener("load",()=>{location.hash="results";setTimeout(()=>{
 const q=i=>document.querySelector(`#rowsR [data-i="${i}"]`),H=(i,c)=>{const e=q(i).querySelector(c);return Math.round(e.clientHeight/parseFloat(getComputedStyle(e).lineHeight))};
 const wide=()=>[...document.querySelectorAll("#rowsR *")].filter(e=>e.getBoundingClientRect().right>q(0).getBoundingClientRect().right+1).length;
 const o={lines:[H(0,".a"),H(0,".g"),H(0,".y")],more:[0,1].map(i=>!q(i).querySelector(".more").hidden),gold1:!!q(1).querySelector(".g"),tag:[0,1].map(i=>q(i).querySelector(".rt").offsetWidth),over:wide()};
 q(0).querySelector(".a").click();
 o.open=q(0).classList.contains("open");o.cut=[...q(0).querySelectorAll(".cl")].some(e=>e.scrollHeight>e.clientHeight+1);o.text=q(0).innerText;o.overOpen=wide();o.aria=q(0).querySelector(".rq").getAttribute("aria-expanded");
 q(0).querySelector(".rq").click();o.closed=!q(0).classList.contains("open");
 const m=document.getElementById("main");o.page=m.scrollWidth-m.clientWidth;
 const e=document.createElement("pre");e.id="measured";e.textContent=JSON.stringify(o);document.body.append(e)},300)})</script>"""


@pytest.mark.skipif(not _chrome(), reason="크롬이 없음")
@pytest.mark.parametrize("width", [1320, 900])
def test_결과_줄은_긴_답_이유_주소에도_안_깨진다(tmp_path, width):
    import html as h

    from ui.dashboard import build, render

    url = "https://example.com/" + "a" * 400
    long = "아주 긴 답이에요. " * 60 + url
    v = [
        {
            **verdict("긴문항-" + "9" * 30, "hallucination"),
            "reason": "이유 " * 200 + url,
        },
        {**verdict("q2", "grounded"), "reason": "맞음"},
    ]
    a = [
        {
            "questionId": v[0]["questionId"],
            "botName": v[0].get("botName"),
            "botVersion": v[0].get("botVersion"),
            "question": "질문 " + url,
            "answer": long + " 답끝",
            "gold_answer": long + " 정답끝",
            "gold_pages": [3],
            "sources": [
                {"source": "안내-" + "b" * 200 + ".pdf", "page": 7, "text": url}
            ],
        },
        {
            "questionId": "q2",
            "botName": v[1].get("botName"),
            "botVersion": v[1].get("botVersion"),
            "question": "짧은 질문",
            "answer": "짧은 답",
            "gold_answer": "짧은 정답",
        },
    ]
    _jl(tmp_path / "verdicts.jsonl", v)
    _jl(tmp_path / "answers.jsonl", a)
    page = render(build([tmp_path / "verdicts.jsonl"], tmp_path / "answers.jsonl"))
    f = tmp_path / "p.html"
    f.write_text(page.replace("</body>", MEASURE + "</body>"), encoding="utf-8")
    r = subprocess.run(
        [
            _chrome(),
            "--headless=new",
            "--no-sandbox",
            "--disable-gpu",
            f"--user-data-dir={tmp_path / 'chrome'}",
            f"--window-size={width},900",
            "--virtual-time-budget=5000",
            "--dump-dom",
            f.as_uri(),
        ],
        capture_output=True,
        timeout=90,
    )
    dom = r.stdout.decode("utf-8", "replace")
    m = re.search(r'<pre id="measured">(.*?)</pre>', dom, re.S)
    assert m, r.stderr.decode("utf-8", "replace")[-800:]
    o = json.loads(h.unescape(m.group(1)))
    assert o["lines"] == [2, 1, 1]  # 봇 답 2줄 · 정답 1줄 · 이유 1줄
    assert o["more"] == [True, False]  # 잘린 줄에만 "더 보기"
    assert o["gold1"] is False  # 맞은 문항은 접혔을 때 정답을 안 보여 준다
    assert o["tag"] == [168, 168]
    assert o["over"] == o["overOpen"] == o["page"] == 0
    assert o["open"] and o["aria"] == "true" and o["closed"] and not o["cut"]
    for s in ("답끝", "정답끝", "7쪽", "접기"):
        assert s in o["text"]


# ── 옵션 창: 보기 설정은 파일에 남고, 지어낸 값은 없다 ──
def test_보기_설정은_저장되고_모르는_값은_버린다(tmp_path):
    from ui.dashboard import load_look, save_look

    f = tmp_path / "새폴더" / "ui.json"
    assert load_look(f) == {}
    assert save_look({"theme": "light", "font": "15", "compact": True, "x": 1}, f)
    assert load_look(f) == {"theme": "light", "font": "15", "compact": True}
    save_look({"theme": "<b>", "font": 99, "compact": "예"}, f)
    assert load_look(f) == {}
    f.write_text("깨진 파일", encoding="utf-8")
    assert load_look(f) == {}


FONT_JS = """<script>addEventListener("load",()=>{const saved=[],looks=[];window.pywebview={api:{save_look:v=>{saved.push(v.font);looks.push({...v})}}};
 location.hash="results";setTimeout(()=>{
 const $=i=>document.getElementById(i),size=()=>String(Math.round(14*document.documentElement.style.getPropertyValue("--fz"))),o={},main=$("main");
 const px=()=>document.querySelector("#rowsR .a").getBoundingClientRect().height;
 const key=c=>dispatchEvent(new KeyboardEvent("keydown",{code:c,ctrlKey:true,cancelable:true}));
 o.first=size();const h=px();for(let i=0;i<9;i++)key("Equal");
 o.max=[size(),px()>h*1.15];document.querySelector("#rowsR .rq").click();o.over=main.scrollWidth-main.clientWidth;
 const mid=e=>{const r=e.getBoundingClientRect();return r.left+r.width/2};o.pager=Math.abs(mid(document.querySelector("#pagerR .pbtns"))-mid($("pagerR")));
 key("Minus");o.minus=size();key("Digit0");o.reset=size();key("Equal");o.plus=size();const wh=(y,c)=>{const e=new WheelEvent("wheel",{deltaY:y,ctrlKey:c,cancelable:true,bubbles:true});main.dispatchEvent(e);return e.defaultPrevented};
 o.wheel=[wh(-100,true),size(),wh(100,true),size(),wh(-100,false),size(),wh(-20,true),size()];o.saved=[...saved];$("optOpen").click();const pick=(k,v)=>{const s=document.querySelector(`#obody [data-k=${k}]`);s.value=v;s.dispatchEvent(new Event("change",{bubbles:true}))};pick("face","nanum");pick("font","15");
 const all=[...document.querySelectorAll("#onav button")].map(b=>b.dataset.p),go=k=>document.querySelector(`#onav [data-p=${k}]`).click(),sw=()=>document.querySelector("#obody [role=switch]"),foot=()=>$("optOK").offsetParent!==null;
 sw().click();o.opt={compact:[document.documentElement.classList.contains("compact"),looks.at(-1).compact],foot:foot()};
 o.opt.soon=["privacy","notify"].map(k=>{go(k);const s=sw(),n=looks.length;s.click();return[s.disabled,s.checked,looks.length===n,s.closest(".orow").querySelector(".soon")!==null]});
 o.opt.over=all.map(k=>{go(k);const b=$("obody");return b.scrollWidth-b.clientWidth});o.opt.rows=all.map(k=>{go(k);return document.querySelectorAll("#obody .orow").length});o.opt.text=all.map(k=>{go(k);return $("obody").textContent}).join(" ");
 $("optX").click();o.opt.closed=[$("opt").hidden,document.documentElement.classList.contains("compact")];
 location.hash="compare";route();const Q=$("cmpTip"),tip=()=>getComputedStyle($("tCmp")).display!=="none",qb=Q.querySelector("button");o.tip=[tip()];qb.click();o.tip.push(tip(),qb.getAttribute("aria-expanded"));{const T=$("tCmp"),b=T.getBoundingClientRect(),k=[...T.children].map(e=>e.getBoundingClientRect());o.box=k.every((r,i)=>r.top>=b.top&&r.bottom<=b.bottom&&r.right<=b.right&&(!i||r.top>=k[i-1].bottom))&&b.top>=main.getBoundingClientRect().top}qb.click();o.tip.push(tip());qb.click();document.querySelector("#v-compare h1").dispatchEvent(new PointerEvent("pointerdown",{bubbles:true}));o.tip.push(tip());qb.click();dispatchEvent.call(document,new KeyboardEvent("keydown",{key:"Escape",bubbles:true}));o.tip.push(tip());
 o.face=[getComputedStyle(document.body).fontFamily.split(",")[0],size()];
 const e=document.createElement("pre");e.id="measured";e.textContent=JSON.stringify(o);document.body.append(e)},300)})</script>"""


@pytest.mark.skipif(not _chrome(), reason="크롬이 없음")
def test_글자_크기와_글꼴은_단축키와_옵션으로_바뀌고_저장된다(tmp_path, monkeypatch):
    import html as h

    from ui import dashboard

    # 내 PC에 저장된 보기 설정과 상관없이 기본 크기에서 시작
    monkeypatch.setattr(dashboard, "LOOK_FILE", tmp_path / "ui.json")
    verdicts, answers, _ = files(tmp_path)
    f = tmp_path / "p.html"
    page = render(build([verdicts], answers))
    f.write_text(page.replace("</body>", FONT_JS + "</body>"), encoding="utf-8")
    r = subprocess.run(
        [
            _chrome(),
            "--headless=new",
            "--no-sandbox",
            "--disable-gpu",
            f"--user-data-dir={tmp_path / 'chrome'}",
            "--window-size=900,900",
            "--virtual-time-budget=5000",
            "--dump-dom",
            f.as_uri(),
        ],
        capture_output=True,
        timeout=90,
    )
    dom = r.stdout.decode("utf-8", "replace")
    m = re.search(r'<pre id="measured">(.*?)</pre>', dom, re.S)
    assert m, r.stderr.decode("utf-8", "replace")[-800:]
    o = json.loads(h.unescape(m.group(1)))
    assert o["first"] == "16" and o["max"] == ["20", True]
    assert o["over"] == 0  # 가장 작은 창에서 가장 크게 해도 옆으로 안 넘친다
    assert o["pager"] < 2  # 쪽 번호는 가운데
    assert o["face"] == ['"Nanum Gothic"', "15"]  # 옵션에서 고른 글꼴 · 크기
    assert (o["minus"], o["reset"], o["plus"]) == ("18", "16", "18")
    assert o["saved"] == ["18", "20", "18", "16", "18", "20", "18"]
    # 옵션: 바꾸면 바로 적용 · 저장되고 확인 버튼이 없다. 없는 기능의 스위치는 안 눌리고 "준비 중"이 붙는다
    assert o["opt"]["compact"] == [True, True] and not o["opt"]["foot"]
    assert o["opt"]["soon"] == [[True, False, True, True]] * 2
    assert o["opt"]["closed"] == [True, True]
    assert max(o["opt"]["over"]) == 0 and min(o["opt"]["rows"]) >= 1
    assert not re.search(r"\bm\d|undefined|null", o["opt"]["text"])
    # 비교의 "?": 눌러야 열리고, 다시 누르기 · 바깥 누르기 · Esc로 닫힌다
    assert o["tip"] == [False, True, "true", False, False, False]
    assert o["box"] is True  # 글이 말풍선 상자 안에 있고 줄끼리 안 겹친다
    # Ctrl + 휠: 위로 크게, 아래로 작게. Ctrl 없이는 보통 스크롤, 아주 조금 움직인 건 아직 안 바뀜
    assert o["wheel"] == [True, "20", True, "18", False, "18", True, "18"]
    for size in o["saved"]:  # 화면이 보내는 크기를 저장 쪽도 모두 안다
        assert dashboard._clean_look({"font": size}) == {"font": size}


def test_예전_파일의_글꼴_14는_새_기본_크기를_막지_않는다(tmp_path):
    from ui.dashboard import load_look, save_look

    f = tmp_path / "ui.json"
    f.write_text('{"theme": "light", "font": "14"}', encoding="utf-8")
    assert load_look(f) == {"theme": "light"}
    f.write_text('{"font": "15"}', encoding="utf-8")
    assert load_look(f) == {"font": "15"}  # 직접 고른 크기는 그대로
    save_look({"font": "14"}, f)  # 이제부터 고른 14도 그대로
    assert load_look(f) == {"font": "14"}


def test_창에서_글자를_끌어서_고를_수_있다():
    """text_select가 없으면 pywebview가 화면 전체의 글자 선택 · 복사를 막는다."""
    import inspect

    from ui import dashboard

    assert "text_select=True" in inspect.getsource(dashboard.serve)


def test_옵션_창에_시안의_지어낸_값이_없다():
    from ui.dashboard import TEMPLATE

    html = TEMPLATE.read_text(encoding="utf-8")
    for fake in ("a1b2", "412", "최신 버전이에요", "127.0.0.1:8765", "Python 3.12"):
        assert fake not in html


# ── 봇 설명서: 봇 설정 파일의 profile 칸 ──
BOT_WITH_KEY = {
    "name": "연습봇",
    "version": "v1",
    "url": "http://127.0.0.1:1/chat",
    "headers": {"Authorization": "Bearer ${BOT_KEY}"},
    "timeout_sec": 10,
}


def _bot_file(folder, extra=None):
    folder.mkdir(parents=True, exist_ok=True)
    f = folder / "a.json"
    text = json.dumps({**BOT_WITH_KEY, **(extra or {})}, ensure_ascii=False)
    f.write_text(text, encoding="utf-8")
    return f


def test_봇_설명서는_profile_칸만_바꾼다(tmp_path):
    from ui.dashboard import bot_options, save_profile

    f = _bot_file(tmp_path)
    assert bot_options(tmp_path)[0]["profile"] == {}
    got = save_profile(
        str(f), {"topic": " 약관 상담 ", "must": "", "x": "버림"}, tmp_path
    )
    assert got == {"ok": True, "profile": {"topic": "약관 상담"}}
    saved = json.loads(f.read_text(encoding="utf-8"))
    assert saved == {**BOT_WITH_KEY, "profile": {"topic": "약관 상담"}}
    assert bot_options(tmp_path)[0]["profile"] == {"topic": "약관 상담"}
    save_profile(str(f), {}, tmp_path)  # 다 지우면 칸도 없앤다
    assert json.loads(f.read_text(encoding="utf-8")) == BOT_WITH_KEY
    assert [p.name for p in tmp_path.iterdir()] == ["a.json"]


def test_봇_설명서는_목록에_없는_파일_예시_봇_긴_글을_안_받는다(tmp_path):
    from ui.dashboard import save_profile

    mine, other = _bot_file(tmp_path / "bots"), _bot_file(tmp_path / "밖")
    before = other.read_bytes()
    p = {"topic": "주제"}
    assert not save_profile(str(other), p, tmp_path / "bots")["ok"]
    assert not save_profile(str(other), p, ((tmp_path / "밖", True),), tmp_path)["ok"]
    assert other.read_bytes() == before
    for long in ({"topic": "가" * 1001}, {"instructions": "가" * 4001}):
        assert not save_profile(str(mine), long, tmp_path / "bots")["ok"]
    assert save_profile(str(mine), {"instructions": "가" * 4000}, tmp_path / "bots")[
        "ok"
    ]


def test_화면에_칸이_없어진_설명서_값도_저장할_때_안_지워진다(tmp_path):
    from ui.dashboard import save_profile

    old = {"topic": "약관", "must": "쪽 적기", "must_not": "지어내기"}
    f = _bot_file(tmp_path)
    f.write_text(json.dumps({**BOT_WITH_KEY, "profile": old}), encoding="utf-8")
    got = save_profile(str(f), {"topic": "", "instructions": " 짧게 답해. "}, tmp_path)
    want = {"must": "쪽 적기", "must_not": "지어내기", "instructions": "짧게 답해."}
    assert got == {"ok": True, "profile": want}
    assert json.loads(f.read_text(encoding="utf-8"))["profile"] == want


def test_응답_대기는_timeout_sec만_바꾸고_이상한_값은_안_받는다(tmp_path):
    from ui.dashboard import bot_options, save_timeout

    f = _bot_file(tmp_path / "bots")
    assert save_timeout(str(f), 240, tmp_path / "bots") == {"ok": True}
    saved = json.loads(f.read_text(encoding="utf-8"))
    assert saved == {**BOT_WITH_KEY, "timeout_sec": 240}
    assert bot_options(tmp_path / "bots")[0]["timeoutSec"] == 240
    for bad in (0, -1, 3601, "60", True):
        assert not save_timeout(str(f), bad, tmp_path / "bots")["ok"]
    example = ((tmp_path / "bots", True),)
    assert not save_timeout(str(f), 60, example, tmp_path)["ok"]
    assert json.loads(f.read_text(encoding="utf-8")) == saved


def test_봇_설명서는_봇에게_보내지_않는다():
    from connect.http_bot import build_request

    bot = {**BOT_WITH_KEY, "profile": {"topic": "비밀주제 ${NO_SUCH_KEY}"}}
    env = {"BOT_KEY": "k"}
    assert build_request(bot, "질문", env) == build_request(BOT_WITH_KEY, "질문", env)


def test_판정은_한국어_화면에서_한글_이름만_보여_준다():
    from judge.run_m0 import VERDICT_TO_BINARY
    from ui.dashboard import TEMPLATE

    html = TEMPLATE.read_text(encoding="utf-8")
    names = re.search(r"const VK=\{(.*?)\};", html).group(1)
    assert set(re.findall(r"(\w+):", names)) == set(VERDICT_TO_BINARY)
    # 한국어 화면은 한글 이름만, 코드 이름은 영어 화면에서만 (#304)
    assert '${LG==="ko"?`<small>${VK[v]||v}</small>`:`<code>${v}</code>`}' in html


def test_실제_값이_없는_시안_화면은_안_들어간다():
    """12/22 시안의 고칠 점 추천 · 실험 비교 · MCP/CI 글은 예시 값이라, 실제 값이 생길 때까지 뺀다."""
    from ui.dashboard import TEMPLATE

    html = TEMPLATE.read_text(encoding="utf-8")
    for fake in (
        "const STG=",
        "RECO=",
        "top_k",
        'id="exp"',
        "mcpServers",
        "--min-score",
    ):
        assert fake not in html, fake


# ── 되묻기 (#291): 새 검사의 켜기 칸 → --clarify, 결과의 대화 보기 ──
TURNS = [
    {"seq": 1, "role": "marker", "text": "보증금이 얼마예요?"},
    {"seq": 2, "role": "bot", "text": "어떤 병인가요? <b>", "clarify": True},
    {"seq": 3, "role": "marker", "text": "360mL 소주병이요"},
    {"seq": 4, "role": "bot", "text": "100원이에요", "clarify": False},
]


def test_되묻기를_켜면_marker_run에_clarify가_붙는다(tmp_path, monkeypatch):
    runner, q = _runner_files(tmp_path, "http://127.0.0.1:9/chat")
    opts = {"bot": "0", "questions": str(q), "judge": "m0"}
    monkeypatch.setenv("OPENAI_API_KEY", KEY)
    assert "--clarify" not in runner.command(opts)[0]
    assert "--clarify" not in runner.command({**opts, "clarify": False})[0]
    cmd, _ = runner.command({**opts, "clarify": True})
    assert cmd[-1] == "--clarify" and KEY not in cmd
    # 규칙 채점(m0)이어도 되묻기 판단에 키가 필요하다. 봇에 묻기 전에 알려 준다
    monkeypatch.delenv("OPENAI_API_KEY")
    with pytest.raises(ValueError, match="OpenAI 키"):
        runner.command({**opts, "clarify": True})


def _clarify_run(tmp_path):
    """q1은 되묻기 1번, q2는 되묻지 않은 대화, q3는 turns가 없는 예전 답."""
    base = {"botName": "bot-a", "botVersion": "v1", "question": "보증금이 얼마예요?"}
    v = [{**verdict("q1", "clarified"), "clarifyCount": 1}]
    v += [verdict("q2", "grounded"), verdict("q3", "grounded")]
    a = [
        {**base, "questionId": "q1", "answer": "100원이에요", "turns": TURNS},
        {**base, "questionId": "q2", "answer": "100원", "turns": TURNS[:2]},
        {**base, "questionId": "q3", "answer": "100원"},
    ]
    _jl(tmp_path / "verdicts.jsonl", v)
    _jl(tmp_path / "answers.jsonl", a)
    return build([tmp_path / "verdicts.jsonl"], tmp_path / "answers.jsonl")


def test_대화는_되물음이_있었던_문항에만_실린다(tmp_path):
    q1, q2, q3 = _clarify_run(tmp_path)["runs"][0]["items"]
    assert q1["clarifyCount"] == 1
    assert [(t["role"], t["text"]) for t in q1["dialogue"]] == [
        (t["role"], t["text"]) for t in TURNS
    ]
    assert q2["dialogue"] is None and q3["dialogue"] is None
    assert q3["clarifyCount"] == 0


def test_시험지마다_되물으면_줄_조건이_적힌_질문_수를_센다(tmp_path):
    from ui.dashboard import question_sets

    q = {"id": "q1", "text": "얼마예요?", "gold_answer": "100원"}
    _jl(tmp_path / "data" / "q.jsonl", [{**q, "clarifyWith": "소주병"}, q])
    assert question_sets(tmp_path)[0]["conditions"] == 1


CLARIFY_JS = """<script>addEventListener("load",()=>{location.hash="results";setTimeout(()=>{
 const q=i=>document.querySelector(`#rowsR [data-i="${i}"]`),o={};
 o.tag=[0,1,2].map(i=>(q(i).querySelector(".cq")||{}).textContent||"");
 o.more=[0,1,2].map(i=>{const m=q(i).querySelector(".more");return m.hidden?"":m.textContent});
 [0,1,2].forEach(i=>q(i).querySelector(".rq").click());
 o.turns=[0,1,2].map(i=>[...q(i).querySelectorAll(".turn")].map(t=>[...t.children].map(c=>c.textContent)));
 const cmd=()=>document.getElementById("sCmd").textContent,key=()=>document.getElementById("sKey").textContent;
 location.hash="setup";setupView();
 o.off=[cmd(),key()];document.getElementById("sClar").click();o.on=[cmd(),key()];
 const e=document.createElement("pre");e.id="measured";e.textContent=JSON.stringify(o);document.body.append(e)},300)})</script>"""


@pytest.mark.skipif(not _chrome(), reason="크롬이 없음")
def test_화면에서_되묻기를_켜고_대화를_펼쳐_본다(tmp_path, monkeypatch):
    import html as h

    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    f = tmp_path / "p.html"
    page = render(_clarify_run(tmp_path))
    f.write_text(page.replace("</body>", CLARIFY_JS + "</body>"), encoding="utf-8")
    r = subprocess.run(
        [
            _chrome(),
            "--headless=new",
            "--no-sandbox",
            "--disable-gpu",
            f"--user-data-dir={tmp_path / 'chrome'}",
            "--virtual-time-budget=5000",
            "--dump-dom",
            f.as_uri(),
        ],
        capture_output=True,
        timeout=90,
    )
    dom = r.stdout.decode("utf-8", "replace")
    m = re.search(r'<pre id="measured">(.*?)</pre>', dom, re.S)
    assert m, r.stderr.decode("utf-8", "replace")[-800:]
    o = json.loads(h.unescape(m.group(1)))
    assert o["tag"] == ["되묻기 1번", "", ""]
    assert o["more"][0] == "대화 보기 ▾" and o["more"][1:] == ["", ""]
    who = {"marker": "MARKER", "bot": "봇"}
    assert o["turns"] == [[[who[t["role"]], t["text"]] for t in TURNS], [], []]
    assert o["off"][0].endswith("--judge m2") and o["off"][1] == "없음키 넣기"
    assert o["on"][0].endswith("--clarify") and o["on"][1] == o["off"][1]


KEY_JS = """<script>addEventListener("load",()=>setTimeout(async()=>{
 const $=i=>document.getElementById(i),o={},sent=[],tick=()=>new Promise(r=>setTimeout(r,20)),ctl=()=>$("okey")?"칸":document.querySelector("#obody [data-key]").parentElement.textContent;
 const B={name:"가",version:"v1",full:"a",file:"a",path:"a",url:"http://a",headers:[],example:false,profile:{}};DATA.setup.bots=[B];
 window.pywebview={api:{save_look(){},save_key:async v=>{sent.push(v);return v==="틀림"?{ok:false,error:"모양 <b>"}:{ok:true}}}};
 location.hash="setup";route();$("sQ").value="q.jsonl";setupFill();o.no=[$("sGo").disabled,$("sWhy").textContent];
 $("sKeyGo").click();const i=$("okey"),save=()=>document.querySelector("[data-key=save]").click();o.open=[!$("opt").hidden,i.type,document.activeElement===i];
 i.value="틀림";save();await tick();o.bad=[$("okeyM").textContent,!!$("okey"),$("sGo").disabled];{const b=$("obody");o.over=b.scrollWidth-b.clientWidth}
 i.value="sk-비밀";i.dispatchEvent(new KeyboardEvent("keydown",{key:"Enter",bubbles:true}));await tick();
 o.ok=[ctl(),$("sGo").disabled,$("sWhy").textContent,$("sKey").textContent,$("mKey").textContent];o.sent=sent;o.left=[...document.body.children].some(x=>x.tagName!=="SCRIPT"&&(x.innerHTML.includes("sk-비밀")||[...x.querySelectorAll("input")].some(i=>i.value.includes("sk-비밀"))));
 document.querySelector("[data-key=edit]").click();o.edit=[ctl(),$("okey").value];$("optX").click();$("optOpen").click();document.querySelector("#onav [data-p=models]").click();o.again=ctl();
 const e=document.createElement("pre");e.id="measured";e.textContent=JSON.stringify(o);document.body.append(e)},300))</script>"""


@pytest.mark.skipif(not _chrome(), reason="크롬이 없음")
def test_키가_없으면_시작이_안_눌리고_옵션에서_넣으면_바로_눌린다(
    tmp_path, monkeypatch
):
    import html as h

    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    f = tmp_path / "p.html"
    page = render(_clarify_run(tmp_path))
    f.write_text(page.replace("</body>", KEY_JS + "</body>"), encoding="utf-8")
    r = subprocess.run(
        [
            _chrome(),
            "--headless=new",
            "--no-sandbox",
            "--disable-gpu",
            f"--user-data-dir={tmp_path / 'chrome'}",
            "--window-size=900,900",
            "--virtual-time-budget=5000",
            "--dump-dom",
            f.as_uri(),
        ],
        capture_output=True,
        timeout=90,
    )
    dom = r.stdout.decode("utf-8", "replace")
    m = re.search(r'<pre id="measured">(.*?)</pre>', dom, re.S)
    assert m, r.stderr.decode("utf-8", "replace")[-800:]
    o = json.loads(h.unescape(m.group(1)))
    assert o["no"] == [True, "OpenAI 키를 먼저 넣어 주세요"]
    assert o["open"] == [True, "password", True]
    assert o["bad"] == ["모양 <b>", True, True] and o["over"] == 0
    assert o["ok"] == ["설정됨 ✓바꾸기", False, "", "설정됨 ✓.env", "설정됨 ✓"]
    assert o["sent"] == ["틀림", "sk-비밀"] and o["left"] is False  # 화면에 안 남는다
    assert o["edit"] == ["칸", ""] and o["again"] == "설정됨 ✓바꾸기"


# ── 형광펜 (#298): report.html과 같은 곳을 칠한다 ──
def _marks_run(tmp_path, grep):
    v = {**verdict("q1", "contradiction"), "detail": {"grep": grep}}
    a = {
        "questionId": "q1",
        "botName": "bot-a",
        "botVersion": "v1",
        "question": "언제예요?",
        "answer": "<b> 1월 1일부터예요[1]",
        "gold_answer": "7월 1일부터",
    }
    _jl(tmp_path / "verdicts.jsonl", [v])
    _jl(tmp_path / "answers.jsonl", [a])
    return build([tmp_path / "verdicts.jsonl"], tmp_path / "answers.jsonl")


GREP = [{"kind": "missing", "text": "7월 1일"}, {"kind": "extra", "text": "1월 1일"}]


def test_형광펜은_칠할_곳이_있을_때만_색_설명과_함께(tmp_path):
    [run] = _marks_run(tmp_path, GREP)["runs"]
    [it] = run["items"]
    assert it["answerMarks"] == [
        ("<b> ", None),
        ("1월 1일", "extra"),
        ("부터예요[1]", None),
    ]
    assert it["goldMarks"] == [("7월 1일", "miss"), ("부터", None)]
    assert [c[0] for c in run["legend"]["colors"]] == ["miss", "extra"]
    assert "꼭 틀린 답은 아니에요" in run["legend"]["note"]
    [run] = _marks_run(tmp_path, [])["runs"]
    assert (
        run["items"][0]["answerMarks"] is None and run["items"][0]["goldMarks"] is None
    )
    assert run["legend"] == {"colors": [], "note": ""}


MARK_JS = """<script>addEventListener("load",()=>{location.hash="results";setTimeout(()=>{
 const m=s=>[...document.querySelectorAll(s+" mark")].map(e=>[e.className,e.textContent]),o={a:m("#rowsR .a"),g:m("#rowsR .g"),key:["dark","light"].map(t=>{document.documentElement.dataset.theme=t;return[...document.querySelectorAll("#mkR mark")].map(e=>e.innerText)}),hidden:document.getElementById("mkR").hidden,text:(document.querySelector("#rowsR .a")||{}).textContent};
 liveDraw({running:false,done:true,hasResult:true,lines:[],outDir:"x",asked:1,judged:1,meta:{total:1},items:DATA.runs[0].items.map(x=>({...x,judged:true}))});o.live=m("#feed");
 {const F=document.getElementById("feed"),T=i=>document.getElementById(i).textContent,N=(n,extra)=>({running:true,lines:[],outDir:"y",meta:{total:200},current:{id:"z",question:"지금 묻는 질문"},items:Array.from({length:n},(_,i)=>({id:"q"+i,question:"질문 "+i+" 긴 글".repeat(60),answer:"긴 봇 답",gold:"정답 글",reason:"판정 이유",verdict:i%4?"grounded":"contradiction",judged:true})),...extra}),n=()=>F.querySelectorAll("[data-i]").length;
  location.hash="live";route();liveDraw(N(3));const kept=F.querySelector("[data-i]");o.row=[n(),F.querySelector(".now").textContent,F.textContent.includes("판정 이유"),new Set([...F.querySelectorAll(".lr")].map(e=>Math.round(e.offsetHeight))).size];
  liveDraw(N(4));o.row.push(F.querySelector("[data-i]")===kept,[...F.querySelectorAll("[data-i]")].map(e=>e.dataset.i).join());
  liveDraw(N(120));o.many=[n(),F.querySelector("[data-i]").dataset.i,T("lvMore").includes("70개"),T("nDone"),T("nWrong")];
  {const L="가".repeat(260),W="긴 글 ".repeat(80),I=(q,a,g)=>({id:"i"+q.length+a.length,question:q,answer:a,gold:g,verdict:"contradiction",judged:true});liveDraw(N(0,{items:[I("짧은 질문","350원","300원"),I(L,L,"300원"),I(W,"350원",L),I(W,W,W)]}));const X=c=>[...F.querySelectorAll(c)].map(e=>e.getBoundingClientRect()),rows=X("[data-i]");
   o.lng=[new Set(rows.map(r=>Math.round(r.height))).size,F.scrollWidth<=F.clientWidth,X(".la").every((r,i)=>r.right<=X(".lg")[i].left),X(".lg").every((r,i)=>r.right<=rows[i].right+1&&r.width>30),new Set(X(".la").map(r=>Math.round(r.left))).size];liveDraw(N(120))}
  const chip=k=>document.querySelector(`#lvF [data-k=${k}]`).click();chip("bad");o.many.push(n(),document.getElementById("lvMore").hidden,F.querySelectorAll(".lr.good").length);chip("all");o.many.push(n(),F.querySelector("[data-i]").dataset.i)}
 const e=document.createElement("pre");e.id="measured";e.textContent=JSON.stringify(o);document.body.append(e)},300)})</script>"""


@pytest.mark.skipif(not _chrome(), reason="크롬이 없음")
def test_화면의_봇_답과_정답에_형광펜이_칠해진다(tmp_path):
    import html as h

    f = tmp_path / "p.html"
    page = render(_marks_run(tmp_path, GREP))
    f.write_text(page.replace("</body>", MARK_JS + "</body>"), encoding="utf-8")
    r = subprocess.run(
        [
            _chrome(),
            "--headless=new",
            "--no-sandbox",
            "--disable-gpu",
            f"--user-data-dir={tmp_path / 'chrome'}",
            "--virtual-time-budget=5000",
            "--dump-dom",
            f.as_uri(),
        ],
        capture_output=True,
        timeout=90,
    )
    dom = r.stdout.decode("utf-8", "replace")
    m = re.search(r'<pre id="measured">(.*?)</pre>', dom, re.S)
    assert m, r.stderr.decode("utf-8", "replace")[-800:]
    o = json.loads(h.unescape(m.group(1)))
    assert o["a"] == [["mk extra", "1월 1일"]] and o["g"] == [["mk miss", "7월 1일"]]
    assert o["live"] == o["a"] + o["g"]
    # 실시간: 한 질문에 한 줄(이 좁은 창에서는 틀린 답만 두 줄), 이유 없음, 지금 묻는 질문은 맨 아래, 그대로인 줄은 다시 안 그림
    assert o["row"] == [3, "묻는 중…지금 묻는 질문", False, 2, True, "0,1,2,3"]
    # 긴 질문 · 긴 답이어도 줄 높이가 같고, 옆으로 안 넘치고, 정답이 안 밀려난다
    assert o["lng"] == [1, True, True, True, 1]
    # 120개여도 최근 50개만 그리고, 위 숫자는 전체를 센다
    assert o["many"] == [50, "70", True, "120/200", "30", 30, True, 0, 50, "70"]
    assert o["key"] == [["빨강", "노랑"], ["빨강", "노랑"]] and o["hidden"] is False
    assert "<b>" in o["text"]  # 봇 답의 태그는 글자로


class _Event:
    def __iadd__(self, f):
        return self


def test_창은_파이썬이_아니라_MARKER_그림으로_뜬다(monkeypatch):
    import types

    from ui import dashboard

    seen = {}
    events = types.SimpleNamespace(
        maximized=_Event(), restored=_Event(), before_show=_Event()
    )
    fake = types.SimpleNamespace(
        create_window=lambda *a, **k: types.SimpleNamespace(events=events),
        start=lambda **k: seen.update(k),
    )
    monkeypatch.setitem(sys.modules, "webview", fake)
    monkeypatch.setattr(dashboard, "_own_taskbar", lambda: seen.update(own=True))
    dashboard.serve("<html></html>")
    assert seen["own"]
    assert Path(seen["icon"]).read_bytes()[:4] == b"\0\0\1\0"  # ico 파일


def test_제목줄_최대화_버튼은_버튼_모양도_같이_바꾼다(monkeypatch):
    import types

    from ui import dashboard

    did = []
    api = dashboard.WindowApi()
    api._window = types.SimpleNamespace(
        maximize=lambda: did.append("max") or api._on_state(True),
        restore=lambda: did.append("restore") or api._on_state(False),
        evaluate_js=did.append,
    )
    # 윈도에서는 윈도에 바로 시킨다. 결과는 같다
    monkeypatch.setattr(
        dashboard.winframe,
        "show",
        lambda w, maximized: w.maximize() if maximized else w.restore(),
    )
    api.toggle_maximize()
    api.toggle_maximize()
    on, off = (f"window.markerMaxed?.({v})" for v in ("true", "false"))
    assert did == ["max", on, "restore", off]


def test_가장자리는_윈도에서만_윈도에_맡긴다(monkeypatch):
    from ui import dashboard

    did = []
    monkeypatch.setattr(dashboard.winframe, "drag_edge", lambda w, e: did.append(e))
    api = dashboard.WindowApi()
    monkeypatch.setattr(dashboard.winframe, "ON", False)
    api.drag_edge("l")
    assert api.native_frame() is False and did == []
    monkeypatch.setattr(dashboard.winframe, "ON", True)
    api.drag_edge("l")
    api.drag_edge("이상한 값")
    assert api.native_frame() is True and did == ["l"]


@pytest.mark.skipif(sys.platform != "win32", reason="윈도 창에만 있는 일")
def test_윈도_창_기능은_남기고_제목_줄_자리만_없앤다():
    import ctypes
    from ctypes import wintypes

    from ui import winframe

    user32 = ctypes.WinDLL("user32")
    user32.CreateWindowExW.restype = ctypes.c_void_p
    user32.GetWindowLongW.argtypes = [ctypes.c_void_p, ctypes.c_int]
    for name in ("GetClientRect", "GetWindowRect"):
        getattr(user32, name).argtypes = [
            ctypes.c_void_p,
            ctypes.POINTER(wintypes.RECT),
        ]
    user32.DestroyWindow.argtypes = [ctypes.c_void_p]
    normal = 0x00CF0000  # 제목 줄 · 테두리 · 최소화 · 최대화가 있는 보통 창 (안 보임)
    hwnd = user32.CreateWindowExW(
        0, "STATIC", "t", normal, 50, 50, 640, 480, None, None, None, None
    )

    def sizes():
        client, whole = wintypes.RECT(), wintypes.RECT()
        user32.GetClientRect(hwnd, ctypes.byref(client))
        user32.GetWindowRect(hwnd, ctypes.byref(whole))
        return (client.right, client.bottom), (
            whole.right - whole.left,
            whole.bottom - whole.top,
        )

    try:
        client, whole = sizes()
        assert client != whole
        winframe.hide_caption(hwnd)
        client, after = sizes()
        assert client == after == whole  # 화면이 창을 꽉 채우고 창 크기는 그대로
        assert user32.GetWindowLongW(hwnd, -16) & normal == normal
    finally:
        user32.DestroyWindow(hwnd)


# ── 화면 다듬기 (#332) ──


def _contrast(a: str, b: str) -> float:
    def lum(h):
        v = [int(h[i : i + 2], 16) / 255 for i in (1, 3, 5)]
        v = [x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4 for x in v]
        return 0.2126 * v[0] + 0.7152 * v[1] + 0.0722 * v[2]

    x, y = sorted((lum(a), lum(b)), reverse=True)
    return (x + 0.05) / (y + 0.05)


def test_흐린_글씨도_세_테마의_배경에서_읽힌다():
    """--dim · --mute · --good은 창 · 옆 메뉴 · 칸 배경 위에서 대비 4.5:1 이상"""
    from ui.dashboard import TEMPLATE

    css = TEMPLATE.read_text(encoding="utf-8")
    base = {}
    for sel in (
        ":root{color-scheme:dark;",
        ":root[data-theme=light]{color-scheme:light;",
        ":root[data-theme=darkplus]{--lime",
    ):
        i = css.index(sel)
        own = dict(
            re.findall(r"--([a-z0-9]+):(#[0-9a-f]{6})\b", css[i : css.index("}", i)])
        )
        base = base or own
        c = {**base, **own}
        for text in ("dim", "mute", "good"):
            for back in ("bg", "bg2", "side"):
                assert _contrast(c[text], c[back]) >= 4.5, (sel, text, back)


def test_채점기_번호는_화면에_안_나온다():
    """이름만 보인다 (m2 → AI 채점). 이름끼리는 서로 달라야 비교에서 구분된다"""
    from pipeline.report import JUDGE_NAMES
    from ui.dashboard import TEMPLATE

    t = TEMPLATE.read_text(encoding="utf-8")
    assert "judgeText=judgeName,judgeTag=v=>esc(judgeName(v));" in t
    assert 'class="jno"' not in t
    assert len(set(JUDGE_NAMES.values())) == len(JUDGE_NAMES)


def test_오답_0개는_회색이고_비교에_화살표가_없다():
    from ui.dashboard import TEMPLATE

    t = TEMPLATE.read_text(encoding="utf-8")
    assert "↗" not in t and "↘" not in t
    assert 'toggle("zero",!s.wrong)' in t and 'toggle("zero",!c.bad)' in t
    assert 'aria-label="파일로 내보내기 · 준비 중"' in t


# 창 폭이 바뀐 알림(matchMedia change)은 화면을 새로 그릴 때 오는데, 바쁜 PC의 헤드리스 크롬은 안 그리고 끝나기도 한다. 그래서 직접 보낸다
SETUP_JS = """<script>addEventListener("load",()=>{DATA.keys.OPENAI_API_KEY=true;location.hash="setup";setTimeout(async()=>{
 const o={},$=i=>document.getElementById(i),set=(e,v)=>{e.value=v;e.dispatchEvent(new Event("input"))},sent=[];
 window.pywebview={api:{save_profile:async(f,p)=>{sent.push(p);return{ok:true,profile:p}},save_timeout:async(f,s)=>{o.wait.push(s);return{ok:true}},start_check:async()=>({ok:false,error:"-"})}};o.wait=[];
 DATA.setup.bots=[{name:"b",version:"v",path:"b.json",full:"b.json",label:"b",headers:[],example:false,profile:{topic:"약관",must:"쪽 적기\\n짧게"}}];
 $("sBot").innerHTML='<option value="0">b</option>';pfFill();setupFill();
 const f=k=>document.querySelector(`#pf [data-pf=${k}]`),d=document.querySelector("#pf details");
 o.boxes=[...document.querySelectorAll("#pf [data-pf]")].map(e=>[e.dataset.pf,e.tagName,d.contains(e),e.maxLength]);o.shown=[f("topic").value,$("pfOld").textContent];o.open=[d.open];o.clean=$("pfSave").disabled;
 set(f("audience"),"가입 고객");set(f("instructions"),"해요체로 답해.\\n짧게 답해.");await pfSave();o.saved=sent[0];
 DATA.setup.bots[0].profile={topic:"약관"};pfFill();o.open.push(d.open);
 const w=$("sWait"),B=DATA.setup.bots[0],ws=()=>[w.value,[...w.options].map(x=>x.textContent)];o.w0=ws();await startCheck();
 B.timeoutSec=90;setupFill();o.w90=ws();w.value="600";w.dispatchEvent(new Event("change"));await 0;setupFill();o.w600=w.value;
 B.example=true;B.timeoutSec=null;setupFill();o.wex=[w.value,w.disabled];B.example=false;
 DATA.questionSets=[{path:"q.jsonl",n:40}];set($("sQ"),"q.jsonl");o.lim={};
 for(const v of ["","5","5개","40","99","0","열 개","-3","2.5"]){set($("sLim"),v);o.lim[v]=[($("sCmd").textContent.match(/--limit (\\d+)/)||[])[1]||"",$("sGo").disabled,$("sLimH").textContent]}
 DATA.questionSets=["q1","T-FIN-W2-02","긴-문항-번호-"+"9".repeat(40)].map(id=>({name:"s",path:id,dir:"d",n:1,rows:[{id,text:"질문",type:"short",facts:[],pages:[],gold:"답"}]}));
 location.hash="questions";route();o.over=[0,1,2].map(i=>{document.querySelectorAll("#qsets button")[i].click();const c=document.querySelector("#qrows td"),r=document.createRange();r.selectNodeContents(c);return[Math.round(r.getBoundingClientRect().right-document.querySelector("#qrows td:nth-child(2) button").getBoundingClientRect().left)<=0,r.getClientRects().length]});
 DATA.runs=[DATA.runs[0],{...DATA.runs[0],name:"둘째",botVersions:["둘째"]}];location.hash="checks";route();runsTable();o.row=[location.hash];const y0=document.querySelectorAll("#runs tr")[1].offsetTop;document.querySelectorAll("#runs tr")[1].cells[1].click();const rb=()=>{const b=$("runBar");return[y0>0&&b.style.transform===`translateY(${y0}px)`,!b.hidden]};o.bar=rb();await new Promise(r=>setTimeout(r,400));o.row.push(location.hash,RUN);location.hash="checks";route();o.bar2=rb();
 o.heads=["checks","setup","live","results","compare","questions","docs","ask"].map(v=>{location.hash=v;route();const s=$("v-"+v),h=s.querySelector("h1").getBoundingClientRect(),m=document.querySelector(".main");m.scrollTop=0;const a=[...s.querySelectorAll(".ph1 .acts>*")].filter(e=>e.offsetParent);const d=s.querySelector(".ph1 p"),k=[...s.querySelectorAll(".ph1~*,.dlist")].filter(e=>e.offsetParent&&e.offsetWidth);return[v,Math.round(h.top),d&&d.offsetParent&&d.textContent?Math.round(d.getBoundingClientRect().top):0,new Set([h.left,...k.map(e=>e.getBoundingClientRect().left)].map(Math.round)).size,a.length?Math.round(s.querySelector(".ph1").getBoundingClientRect().bottom-Math.max(...a.map(e=>e.getBoundingClientRect().bottom))):null]});
 {const R=DATA.runs;DATA.runs=[R[0],{...R[0],name:"이전"}];DATA.runs[0]={...R[0],items:R[0].items.map(x=>({...x,answer:"긴 답이에요. ".repeat(900)}))};$("cA").dataset.n="";location.hash="compare";route();const M=document.querySelector(".main"),b=e=>e.getBoundingClientRect().bottom,m=b(M),d=$("qd"),g=$("qg");o.fill=[M.scrollHeight-M.clientHeight<=1,m-b(d)>0&&m-b(d)<30,Math.abs(b(d)-b(g))<=1,d.scrollHeight>d.clientHeight,$("dt").offsetHeight<90,/→/.test($("dt").textContent)];{const mk=(n,v)=>({...R[0],name:n,items:v.map((x,i)=>({id:"z"+i,type:"short",question:"질문",answer:"답",verdict:x}))});DATA.runs=[mk("후",["grounded","grounded"]),mk("전",["grounded","contradiction"])];$("cA").dataset.n="";compareView();o.score=[...$("dt").children].map(e=>e.textContent)}DATA.runs=R;$("cA").dataset.n=""}
 {const D=DATA.documents,Q=DATA.questionSets;DATA.documents=Array.from({length:2000},(_,i)=>({name:"문서 "+i,path:"data/"+i+".pdf",dir:"data"}));DATA.questionSets=[{name:"s",path:"s",dir:"d",n:2,rows:[{id:"a",text:"가",type:"short",facts:[],pages:[1],gold:"답",source:"문서 7.pdf"},{id:"b",text:"나",type:"short",facts:[],pages:[1],gold:"답",source:"문서 7.pdf"}]}];location.hash="docs";route();drawDocs();$("dcFree").click();
  let n=0;const N=String.prototype.normalize;String.prototype.normalize=function(f){n++;return N.call(this,f)};drawDocs();String.prototype.normalize=N;o.docs=[$("dcList").querySelector("button").textContent.slice(0,10),n];DATA.documents=D;location.hash="questions";route();o.qch=[$("qchips").hidden];DATA.questionSets[0].rows[1].type="trap";drawQS();o.qch.push($("qchips").hidden,[...$("qchips").children].map(e=>e.textContent));DATA.questionSets=Q}
 {const D=DATA.documents,R0=DATA.runs,api=window.pywebview.api,wait=f=>new Promise((ok,no)=>{let n=0;const t=setInterval(()=>{if(f()){clearInterval(t);ok()}else if(++n>200){clearInterval(t);no(Error("wait "+f))}},10)});
  const pg=(n,bad)=>({pages:Array.from({length:n},(_,i)=>({page:i+1,text:"쪽 글 "+(i+1),ocr:bad.includes(i+1),why:bad.includes(i+1)?["글자 층 없음"]:[]}))}),read=[];
  const docs={"data/가.pdf":pg(4,[]),"data/나.pdf":pg(5,[4]),"data/남.pdf":pg(2,[1])};const D1=p=>docs[p]||pg(1,[]),asked=[];let slow=0;
  api.read_document=async p=>{read.push(p);const x=D1(p),w=p.includes("큰")&&slow-->0;return{n:x.pages.length,wait:w,hard:w?[]:x.pages.filter(y=>y.ocr)}};
  api.document_text=async(p,n)=>({text:D1(p).pages[n-1].text});api.document_rows=async(p,ns)=>{asked.push(ns.length);return{rows:Object.fromEntries(ns.map(n=>[n,D1(p).pages[n-1].text]))}};
  api.document_find=async(p,q)=>slow>0?{wait:true}:{pages:D1(p).pages.filter(y=>y.text.includes(q)).map(y=>y.page)};
  DATA.documents=["가","나","남"].map(n=>({name:n,path:`data/${n}.pdf`,dir:"data"}));
  const q=(id,v,s,p,type)=>({id,type:type||"short",question:"질문 "+id,answer:"답",verdict:v,goldSource:s,goldPages:p,sources:[],bot:"봇A"}),pickBot=b=>{$("dcBot").value=b;$("dcBot").dispatchEvent(new Event("change"))};
  DATA.runs=[{...R0[0],items:[q("a","grounded","가.pdf",[2]),q("b","contradiction","나.pdf",[4]),q("c","contradiction","가.pdf",[3]),q("d","contradiction","없는 문서.pdf",[9]),q("e","grounded",null,[]),q("t","grounded",null,[],"trap"),q("f","contradiction","가.pdf",[99])]},{...R0[0],name:"딴 검사",items:[q("z","grounded","남.pdf",[1])]}];
  loadRun(0);location.hash="docs";route();o.dBot=[$("dcBot").value,[...$("dcBot").options].filter(e=>/추가|문서/.test(e.textContent)).length,$("dcRun").options.length,$("dcFT").textContent.includes("아직 연결하지 않았어요"),$("dcFx").hidden];const rows=()=>[...document.querySelectorAll("#dcList button")].map(b=>[...b.children].map(x=>x.textContent.trim()).filter(Boolean).join("|"));
  await wait(()=>!rows().some(x=>x.includes("읽기 전")));o.dRun={rows:rows(),read:[...read],none:$("dcNo").textContent,miss:$("chunks").textContent,sel:$("dcName").textContent};
  /* 1,800쪽: 화면에는 보이는 쪽만 있고, 멀리 있는 쪽도 바로 열린다 */
  {const D0=DATA.documents,R1=DATA.runs,C=$("chunks"),G=$("dcg"),body=()=>$("chunkD").textContent,at=()=>C.querySelector("[aria-pressed=true]")?.dataset.c,go=v=>{G.value=v;G.dispatchEvent(new KeyboardEvent("keydown",{key:"Enter"}))};
   docs["data/큰.pdf"]=pg(1800,[1700]);DATA.documents=[...D0,{name:"큰",path:"data/큰.pdf",dir:"data"}];slow=2;asked.length=0;drawDocs();o.free=[$("dcFree").textContent];$("dcFree").click();o.free.push($("dcFT").textContent.startsWith("어느 봇에도 안 붙은"),$("dcV").hidden,document.querySelectorAll("#dcList button").length);await wait(()=>document.querySelector('#dcList [data-p="data/큰.pdf"]'));document.querySelector('#dcList [data-p="data/큰.pdf"]').click();
   await wait(()=>body().includes("쪽 글 1"));o.dcg=[G.hidden];o.big=[$("dcList").textContent.includes("확인하는 중")];go("1200");await wait(()=>body().includes("쪽 글 1200")&&/쪽 글 1200/.test(C.querySelector("[aria-pressed=true]")?.textContent));
   const a=C.querySelector("[aria-pressed=true]").getBoundingClientRect(),b=C.getBoundingClientRect();o.big.push(at(),a.top>=b.top-1&&a.bottom<=b.bottom+1,C.querySelectorAll(".chunk").length<80,Math.max(...asked)<80);
   go("1801");o.big.push(body().includes("이 문서는 1800쪽까지라서 1801쪽이 없어요"),at());C.scrollTop=1e9;await wait(()=>/쪽 글 1800/.test(C.lastElementChild.textContent));o.big.push(C.lastElementChild.dataset.c);
   $("dcq").value="글 17";$("dcq").dispatchEvent(new Event("input"));await wait(()=>body().includes("쪽 글 17")&&at()==="17");o.big.push(C.querySelector(".chunk:nth-of-type(2)").dataset.c);await wait(()=>!$("dcList").textContent.includes("확인하는 중"));
   $("dcBack").click();o.free.push($("dcBot").value,$("dcV").hidden);document.querySelector('#dcList [data-p="data/가.pdf"]').click();await wait(()=>body().startsWith("2쪽"));o.dcg.push(G.hidden,$("dcq").hidden);DATA.documents=D0;pickBot("봇A");o.free.push($("dcFree").hidden);await wait(()=>!rows().some(x=>x.includes("읽기 전")));
   /* 폴더 연결: 없던 정답 문서가 붙고, 새 PDF는 표시와 함께 나오고, 끊으면 돌아온다 */
   {const K=(n,v,b)=>({name:n,path:`C:/f/${v}/${n}.pdf`,dir:"f/"+v,linked:true,v,bots:[b||"봇A"]}),fold=x=>({"봇A":{path:"C:/f",name:"f",gone:false,n:1,more:false,...x}});let next={folders:fold(),sig:"1",documents:[...D0,K("없는 문서","a"),K("안 쓴 것","a"),K("남의 것","a","봇B")]};
    api.link_folder=async()=>next;api.linked_documents=async()=>next;api.unlink_folder=async()=>next;const idle=()=>new Promise(r=>setTimeout(r,60)),row=n=>rows().find(x=>x.startsWith(n))||"",top=()=>rows().map(x=>x.split("|")[0]);o.lk=[row("없는 문서").includes("이 PC에 없어요")];
    $("dcLink").disabled=false;$("dcLink").click();await idle();o.lk.push(row("없는 문서").includes("이 PC에 없어요"),top().at(-1),top().length,$("dcFT").textContent,$("dcLink").textContent);
    next={folders:fold({n:4}),sig:"2",documents:[...next.documents,K("새것","b"),K("안 쓴 것","b")]};await lookDocs();await idle();o.lk.push(top().slice(-4),$("dcFT").textContent.includes("새 PDF 2개가 생겼어요"));
    next={folders:fold({gone:true}),sig:"3",documents:D0};await lookDocs();o.lk.push($("dcFT").textContent.startsWith("연결한 폴더를 찾을 수 없어요"),row("없는 문서").includes("이 PC에 없어요"));
    next={folders:{},sig:"4",documents:D0};$("dcFx").click();await idle();o.lk.push($("dcFx").hidden,$("dcLink").textContent);delete api.linked_documents;await wait(()=>!rows().some(x=>x.includes("읽기 전")))}}
  {const C=$("chunks"),pick=()=>C.querySelector("[aria-pressed=true]"),q=$("dcq"),find=v=>{q.value=v;q.dispatchEvent(new Event("input"))},seen=()=>{const a=pick().getBoundingClientRect(),b=C.getBoundingClientRect();return a.top>=b.top-1&&a.bottom<=b.bottom+1};let H;
   const was=document.querySelector("#dcList [aria-pressed=true]").dataset.p,go=p=>document.querySelector(`#dcList [data-p="${p}"]`).click(),z=document.documentElement.style;go("data/가.pdf");H=[...document.querySelectorAll("#v-docs .dcgrid .dh")].map(e=>e.getBoundingClientRect());z.setProperty("--fz","1.4");C.style.maxHeight="110px";
   find("쪽 글 4");await wait(()=>$("chunkD").textContent.startsWith("4쪽"));o.dFind=[pick()?.dataset.c,$("chunkD").textContent.startsWith("4쪽")];C.scrollTop=0;find("");o.dFind.push(pick().dataset.c,seen(),H[0].height===H[1].height);C.style.maxHeight="";z.removeProperty("--fz");go(was);
   o.dLine=[...$("dcMini").children].map(e=>getComputedStyle(e).paddingLeft)}
  const open=async(i,k)=>{location.hash="results";route();R.open.add(i);R.render();document.querySelector(`#rowsR [data-i="${i}"] .gp`).click();o[k+"0"]=document.querySelector(`#rowsR [data-i="${i}"]`).classList.contains("open");await wait(()=>!$("v-docs").hidden);await new Promise(r=>setTimeout(r,30));return[$("dcName").textContent,document.querySelector("#chunks [aria-pressed=true]")?.dataset.c,($("dcWho")||{}).textContent||"",$("chunkD").textContent]};
  o.dBad=await open(1,"dBad");o.dGood=await open(2,"dGood");o.dMiss=await open(3,"dMiss");o.dOver=await open(6,"dOver");
  $("chunkD").querySelector(".go")?.click();
  location.hash="docs";route();api.add_documents=async()=>null;$("dcAdd").disabled=false;$("dcAdd").click();await 0;o.dCancel=$("dcAddM").textContent;
  api.add_documents=async b=>({added:["data/새것.pdf"],same:[],errors:[{name:"<b>.pdf",error:"PDF 파일이 아니에요"}],documents:[...DATA.documents,{name:"새것",path:"data/새것.pdf",dir:"data",bots:[b]}]});$("dcAdd").click();await wait(()=>rows()[0].includes("모두 읽었어요"));o.dAdd=[rows()[0],$("dcAddM").textContent,$("dcName").textContent];
  $("dcRun").value="1";$("dcRun").dispatchEvent(new Event("change"));await wait(()=>rows().some(x=>x.startsWith("남|2쪽|정답에 쓴")));o.dOther=[RUN,rows()];
  DATA.documents=D;DATA.runs=R0;loadRun(0)}
 {$("optOpen").click();const f=document.querySelector(".otree input"),c=getComputedStyle(f);o.find=[f.placeholder==="옵션 검색",c.backgroundImage.includes("svg"),parseFloat(c.paddingLeft)>=parseFloat(c.backgroundPositionX)+parseFloat(c.backgroundSize)+4];document.querySelector("#opt .x").click()}
 {const D=document.documentElement,was=D.dataset.theme,box=document.createElement("div");box.innerHTML='<div class="pick"><select><option>가</option><option disabled>나</option><option>다</option></select></div><div class="form"><input type="text"><input type="number"></div><div class="askf"><textarea></textarea></div>';document.body.append(box);o.ring={};
  for(const t of["light","dark","darkplus"]){D.dataset.theme=t;o.ring[t]=[...new Set([...box.querySelectorAll("select,input,textarea"),$("fold")].map(e=>{e.focus({focusVisible:true});const c=getComputedStyle(e);return c.outlineStyle+" "+c.outlineColor}))]}
  D.dataset.theme=was;const s=box.querySelector("select"),key=k=>{s.dispatchEvent(new KeyboardEvent("keydown",{key:k,bubbles:true,cancelable:true}));return s.selectedIndex};let n=0;s.onchange=()=>n++;o.keys=CSS.supports("appearance:base-select")&&!/Mac/.test(navigator.platform)?[key("ArrowDown"),key("ArrowDown"),key("ArrowUp"),key("End"),key("Home"),n]:null;box.remove()}
 {const B=document.querySelector(".body"),F=$("fold"),mid=e=>{const r=e.getBoundingClientRect();return Math.round(r.top+r.height/2)},ys=()=>[mid(F),...[...document.querySelectorAll(".menu .mi")].map(mid)],a=ys();B.style.transition="none";F.click();const b=ys(),was=B.classList.contains("folded");F.click();o.side=[was,a,b]}
 {location.hash="results";route();const q=()=>document.querySelector("#rowsR .rq"),us=e=>getComputedStyle(e).userSelect,open=()=>!!document.querySelector("#rowsR .ri.open"),hit=n=>{getSelection().selectAllChildren(q());q().dispatchEvent(new MouseEvent("click",{bubbles:true,detail:n}));return open()};if(open())q().click();
  o.pick=[us(q()),us(document.querySelector(".menu")),us($("askRe")||document.querySelector(".tbtn")),hit(1),hit(0)];getSelection().removeAllRanges();q().click()}
 o.menu=await new Promise(done=>{const f=document.createElement("iframe");f.style.cssText="position:fixed;left:0;top:0;width:800px;height:600px";f.onload=async()=>{const d=f.contentDocument;d.addEventListener("click",e=>e.preventDefault(),true);const F=d.getElementById("fold"),B=d.querySelector(".body"),M=d.querySelector(".main"),A=()=>B.classList.contains("folded"),X=()=>Math.round(M.getBoundingClientRect().left),n=[A(),X()];
  F.click();n.push(A(),X(),d.querySelector(".side").offsetWidth);d.querySelector('.menu a[data-v="docs"]').click();n.push(A());F.click();B.click();n.push(A());
  f.style.width="1300px";f.contentWindow.mqs.forEach(m=>m.matches||m.dispatchEvent(new Event("change")));B.style.transition="none";const w=[A()];F.click();w.push(A(),F.getAttribute("aria-label"));w.push(X());F.click();done([n,w]);f.remove()};f.srcdoc=PAGE;f.srcdoc=f.srcdoc.replace("<head>",`<head><script>{const m=matchMedia.bind(window);window.mqs=[];window.matchMedia=q=>{const x=m(q);mqs.push(x);return x}}<\\/script>`);document.body.append(f)});
 const run=(name,n,bad)=>({name,file:"",modified:"",markerVersion:"m0",botVersions:[name],items:Array.from({length:n},(_,i)=>({id:"T-"+(i+1),type:"short",question:"질문 "+(i+1),answer:"답",reason:"",verdict:bad.includes(i+1)?"contradiction":"grounded"}))});
 const cmp=(n,bad)=>{DATA.runs=[run("이후",n,bad),run("이전",n,[])];$("cA").dataset.n="";compareView()};
 const ls=()=>[[...document.querySelectorAll("#qg .qi span:first-child")].map(x=>+x.textContent),+document.querySelector("#qg [aria-selected] span")?.textContent,$("qd").textContent.includes("질문 "+(CQ+1))];
 const find=v=>set($("qs"),v),pick=k=>document.querySelector(`#qnF [data-k=${k}]`).click(),key=k=>$("qg").dispatchEvent(new KeyboardEvent("keydown",{key:k,cancelable:true}));
 {const mk=(name,bot,v,ids,m)=>({name,file:"",modified:"",markerVersion:m||"m2",bots:[bot],botVersions:[bot+" "+v],items:ids.map(i=>({id:"T"+i,type:"short",question:"질문"+i,answer:"답",verdict:"grounded"}))}),A=[1,2,3];
  const at=(n,d)=>({...n,modified:d}),bad=(r,...k)=>(k.forEach(i=>r.items[i].verdict="contradiction"),r),nm=i=>DATA.runs[+$(i).value].name,T=i=>$(i).textContent,opts=i=>[...$(i).options].map(x=>x.textContent),load=r=>{DATA.runs=r;$("cA").dataset.n="";compareView()},now=()=>[nm("cA"),nm("cB")],vis=i=>!!$(i).offsetParent;
  const sel=(i,t)=>{$(i+"K").click();[...$(i+"P").querySelectorAll("[data-k]")].find(x=>x.querySelector("span").textContent===t).click()},mode=m=>document.querySelector(`.cmode [data-m=${m}]`);
  location.hash="compare";route();const d=new Date(),day=String(d.getMonth()+1).padStart(2,"0")+"/"+String(d.getDate()).padStart(2,"0");
  load([at(mk("가-v2-딴","가","v2",[8,9]),day+" 09:00"),mk("나-v1","나","v1",A),mk("가-v10","가","v10",A),bad(mk("가-v2","가","v2",A),0),mk("가-v3-딴","가","v3",[8,9]),mk("가-v10-옛","가","v10",A),bad(mk("가-v1","가","v1",A),0,1),mk("가-v2-m1","가","v2",A,"m1")]);
  const dim=i=>[...$(i).options].filter(x=>x.disabled).map(x=>x.textContent),vv=()=>[T("cBotT"),T("cVAT"),T("cBot2T"),T("cVBT")],G=i=>[...$(i).options].map(x=>x.textContent+" "+(x.dataset.why||""));
  /* 처음: 가장 높은 버전과, 같은 시험지로 돌린 바로 앞 버전. 네 칸은 크기와 높이가 같다 */
  const bx=i=>$(i).getBoundingClientRect();o.cv=[now(),vv(),opts("cVA"),opts("cVB"),dim("cVB"),$("cA").offsetParent,G("cVA"),G("cVB"),T("fair"),[Math.abs(bx("cBotK").width-bx("cBot2K").width)<1,Math.abs(bx("cVAK").width-bx("cVBK").width)<1,new Set(["cBotK","cVAK","cBot2K","cVBK"].map(i=>bx(i).top)).size]];
  /* 낮은 버전 → 높은 버전만. 시험지가 달라지면 이후도 바뀐다 */
  sel("cVA","v1");o.cv.push(vv(),opts("cVB"));sel("cVB","v2");o.cv.push(now());sel("cVA","v2");o.cv.push(vv(),dim("cVB"));sel("cVB","v10");
  /* 채점기만 바꿔 비교는 있을 때만 */
  o.cv.push(vis("cJg"));$("cJg").querySelector("button").click();o.cv.push(now(),T("cVBT"),vis("cJg"));
  /* 오른쪽 봇만 바꾸면 다른 봇과 비교, 왼쪽 봇을 바꾸면 따라온다. */
  sel("cBot2","나");o.cv.push(vv(),T("fair").includes("봇만 바뀜"));sel("cBot2","가");o.cv.push(vv().join(" "));sel("cBot","나");o.cv.push(vv().join(" "));sel("cBot","가");o.cv.push(vv().join(" "));
  /* 버전이 많고 여러 번 검사해도 버전마다 한 줄. 많으면 찾는 칸이 나온다. 비교할 다른 봇이 없으면 새 검사로 */
  load([...Array.from({length:90},(_,i)=>mk("x"+i,"가","v"+(9-i%9),A)),mk("다","다","v1",[7])]);const K=$("cVAK"),P=$("cVAP"),ky=(e,k)=>e.dispatchEvent(new KeyboardEvent("keydown",{key:k,bubbles:true,cancelable:true}));
  K.click();const I=P.querySelector("input");o.rp=[now(),P.querySelectorAll("[data-k]").length,document.activeElement===I,vis("cJg"),G("cVA")[0]];
  I.value="v3";I.dispatchEvent(new Event("input"));ky(I,"Enter");o.rp.push(P.hidden,T("cVAT"),document.activeElement===K);K.click();P.querySelector("input").value="없음";P.querySelector("input").dispatchEvent(new Event("input"));o.rp.push(P.textContent);ky(P.querySelector("input"),"Escape");o.rp.push(P.hidden);
  $("cBot2K").click();const Z=$("cBot2P");o.rp.push([...Z.querySelectorAll("[data-k]")].map(x=>x.innerText),Z.querySelector(".pf0").innerText);[...Z.querySelectorAll("[data-k]")][1].click();o.rp.push(T("cBot2T"),Z.hidden);
  {const Q=DATA.questionSets,was=$("sQ").value;DATA.questionSets=[{name:"딴",path:"data/딴.jsonl",n:1,rows:[{id:"q",text:"x"}]},{name:"맞",path:"data/맞.jsonl",n:3,rows:A.map(i=>({id:"T"+i,text:"질문"+i}))}];Z.querySelector("[data-new]").click();route();o.rp.push(location.hash,$("sQ").value,T("sBotM"),RUNNING);DATA.questionSets=Q;qPut(was);$("sBotM").textContent=""}
  /* 버전이 하나뿐이면 다시 검사한 것끼리, 검사가 하나면 고를 수 없다 */
  location.hash="compare";route();load([mk("새","가","v1",A),mk("옛","가","v1",A)]);o.one=[now(),T("cVBT")];load([mk("새","가","v1",A)]);o.one.push($("cBotK").disabled,vv());load([mk("새","나","v1",[8]),mk("옛","가","v1",A)]);o.one.push(vv(),$("qd").innerText);
  /* 가장 최근 검사가 중간에 멈춘 것이면 끝까지 돌린 것 중 최근 것. 멈춘 것뿐이면 그것이라도 겹치는 질문만 */
  const cut=(n,v)=>({...mk(n,"가",v,[1,2]),cut:true});load([cut("v2-멈춤","v2"),cut("v1-멈춤","v1"),mk("v2-새","가","v2",A),mk("v2-옛","가","v2",A),mk("v1-끝","가","v1",A)]);o.one.push(now(),opts("cVB"));load([cut("v2-멈춤","v2"),mk("v1-끝","가","v1",A)]);o.one.push(now(),T("fair"))}
 {const g=["grounded","grounded","contradiction"],mk=(name,bot,v,n=3)=>({name,file:"",modified:"",markerVersion:"m2",bots:[bot],botVersions:[bot+" "+v],summary:{},items:g.slice(0,n).map((x,i)=>({id:"L"+i,type:"short",question:"목록"+i,answer:"답",verdict:x}))}),tr=()=>[...document.querySelectorAll("#runs tr")],txt=()=>tr().map(e=>e.cells[1].textContent),ck=i=>tr()[i].querySelector("input").click(),T=i=>$(i).textContent,vis=i=>!!$(i).offsetParent;
  /* 같은 봇 · 버전 · 시험지는 한 줄로. 폴더 이름은 마우스를 올리면 나온다 */
  const calls=[],P0=window.pywebview;window.pywebview={api:{delete_runs:async p=>(calls.push(p.map(x=>x.name)),{n:p.length})}};
  DATA.runs=[mk("a3","가","v2"),mk("a2","가","v2"),mk("b1","나","v1"),mk("a1","가","v2"),{...mk("a0","가","v2",2),cut:true},...Array.from({length:45},(_,i)=>mk("c"+i,"다","v"+(i+1)))];RUN=0;location.hash="checks";route();rDraw();
  o.list=[txt().slice(0,3),tr().length,T("rAdd"),[...tr()[0].cells].slice(1,7).map(c=>c.textContent),tr()[2].cells[3].textContent,tr()[0].cells[1].title,vis("cRec"),getComputedStyle(tr()[0].cells[6]).display];
  /* 접힌 채로 체크하면 보이는 한 줄만 지운다. 펼쳐서 체크한 줄을 접으면 체크가 풀린다 */
  ck(0);$("rDel").click();o.list.push(T("rAskT"),[...$("rAskL").children].map(e=>e.textContent),T("rAskK"));$("rYes").click();await 0;o.list.push(calls[0]);
  tr()[0].querySelector("[data-g]").click();o.list.push(txt().slice(0,4),rPick());ck(1);o.list.push(rPick());$("rDel").click();o.list.push($("rAskK").hidden);$("rNo").click();tr()[0].querySelector("[data-g]").click();o.list.push(rPick(),T("rDel"));
  /* 모두 고르기는 보이는 줄만. 더 보기와 봇 고르기 */
  $("rAll").click();o.list.push(rPick().length,$("rAll").checked);$("rAdd").firstChild.click();o.list.push(tr().length,$("rAll").checked,T("rAdd"));$("rAll").click();$("rAll").click();o.list.push(rPick().length);
  $("rBotK").click();o.list.push([...$("rBotP").querySelectorAll("[data-k]")].map(e=>e.innerText));$("rBotP").querySelectorAll("[data-k]")[2].click();o.list.push(txt(),rPick(),vis("rAdd"),T("rBotT"));
  RPK.clear();DATA.runs=[mk("a3","가","v2")];rDraw();o.list.push(vis("rBotW"),RL.bot,txt(),vis("cOk"),T("cOk"),$("cOkW").title);
  /* 사람 채점이 있으면 재현율 · 정밀도가 그 자리에 */
  DATA.runs[0].labels={n:3,recall:.8,precision:.9};rDraw();o.list.push(vis("cOk"),vis("cRec"),vis("cPre"),T("cRec"),tr()[0].cells[6].textContent,T("cCost"));DATA.runs[0].summary={costTotalUsd:.02};rDraw();o.list.push(T("cCost"));window.pywebview=P0;rSel()}
 location.hash="compare";route();o.nav={};cmp(5,[2]);o.nav.few=ls();
 cmp(1000,[3,40,997]);DATA.runs[1].items[39].verdict="contradiction";DATA.runs[1].items[6].verdict="partial";DATA.runs=DATA.runs.map(r=>({...r}));$("cA").dataset.n="";compareView();
 const top=()=>{const[a,b,c]=ls();return[a.slice(0,5),b,c]};o.nav.first=top();o.nav.n=[...document.querySelectorAll("#qnF em")].map(x=>+x.textContent);
 key("ArrowDown");o.nav.down=top()[1];key("End");const L=$("qg").getBoundingClientRect(),E=document.querySelector("#qg [aria-selected]").getBoundingClientRect();o.nav.end=[top()[1],E.bottom<=L.bottom+1&&E.top>=L.top-1];
 document.querySelectorAll("#qg .qi")[4].click();o.nav.click=top()[1];pick("w");o.nav.worse=ls();pick("all");find("질문 99");o.nav.text=ls();find("7");o.nav.num=top();find("없는 말");o.nav.none=[$("qg").textContent,$("qd").hidden];find("");o.nav.back=[document.querySelectorAll("#qg .qi").length,$("qd").hidden];
 const e=document.createElement("pre");e.id="measured";e.textContent=JSON.stringify(o);document.body.append(e)},300)})</script>"""


@pytest.mark.skipif(not _chrome(), reason="크롬이 없음")
def test_새_검사_설명서는_네_칸이고_질문_개수는_직접_적는다(tmp_path):
    import html as h

    f = tmp_path / "p.html"
    page = render(_clarify_run(tmp_path))
    f.write_text(
        page.replace(
            "</body>",
            SETUP_JS.replace(
                "=PAGE;", "=" + json.dumps(page).replace("<", "\\u003c") + ";"
            )
            + "</body>",
        ),
        encoding="utf-8",
    )
    r = subprocess.run(
        [
            _chrome(),
            "--headless=new",
            "--no-sandbox",
            "--disable-gpu",
            f"--user-data-dir={tmp_path / 'chrome'}",
            "--window-size=1320,900",
            "--virtual-time-budget=60000",  # 화면 속 시간이라 실제로는 몇 초
            "--dump-dom",
            f.as_uri(),
        ],
        capture_output=True,
        timeout=90,
    )
    dom = r.stdout.decode("utf-8", "replace")
    m = re.search(r'<pre id="measured">(.*?)</pre>', dom, re.S)
    assert m, r.stderr.decode("utf-8", "replace")[-800:]
    o = json.loads(h.unescape(m.group(1)))
    # 주제와 대상은 따로 보이고, 선택 사항은 접어 둔다. 적어 둔 것이 있으면 펼친다
    assert o["boxes"] == [
        ["topic", "INPUT", False, 1000],
        ["audience", "INPUT", False, 1000],
        ["instructions", "TEXTAREA", True, 4000],
    ]
    assert (
        o["shown"] == ["약관", "전에 적은 해야 할 것: 쪽 적기\n짧게"]
        and o["clean"] is True
    )
    assert o["open"] == [True, False]
    assert o["saved"] == {
        "topic": "약관",
        "audience": "가입 고객",
        "instructions": "해요체로 답해.\n짧게 답해.",
    }
    # 비교: 질문 목록은 나빠진 것부터. 개수와 상관없이 같은 모양이고, 거르기 · 찾기 · 화살표 키가 된다
    # 비교: 검사가 아니라 봇과 버전으로 고른다
    assert o["cv"] == [
        ["가-v2", "가-v10"],
        ["가", "v2", "가", "v10"],
        ["v3", "v2", "v1"],
        ["v10", "v3"],
        [],
        None,
        ["v3 ", "v2 67%", "v1 33%"],
        ["v10 100%", "v3 "],
        "봇만 바뀜질문 3개",
        [True, True, 1],
        ["가", "v1", "가", "v10"],
        ["v10", "v3", "v2"],
        ["가-v1", "가-v2"],
        ["가", "v2", "가", "v3"],
        [],
        True,
        ["가-v2-m1", "가-v2"],
        "v2 (채점기만 다름)",
        False,
        ["가", "v2", "나", "v1"],
        True,
        "가 v2 가 v10",
        "나 v1 가 v10",
        "가 v2 가 v10",
    ]
    assert o["rp"] == [
        ["x1", "x0"],
        8,
        True,
        False,
        "v8 100%",
        True,
        "v3",
        True,
        "맞는 것이 없어요",
        True,
        ["가", "다\n같은 시험지로 검사한 적이 없어요"],
        "비교할 다른 봇이 아직 없어요.\n이 시험지로 새 검사",
        "가",
        False,
        "#setup",
        "data/맞.jsonl",
        "시험지는 골라 뒀어요. 검사할 봇을 골라 주세요.",
        False,
    ]
    assert o["one"] == [
        ["옛", "새"],
        "v1 (다시 검사한 것)",
        True,
        ["가", "v1", "비교할 결과가 없어요", "–"],
        ["가", "v1", "나", "v1"],
        "두 쪽을 같은 시험지로 검사한 적이 없어서 비교할 질문이 없어요. 이전 쪽과 같은 시험지로 새로 검사하면 비교할 수 있어요.\n\n이 시험지로 새 검사",
        ["v1-끝", "v2-새"],
        ["v2"],
        ["v1-끝", "v2-멈춤"],
        "봇만 바뀜겹치는 질문 2개만 비교해요",
    ]
    nav = o["nav"]
    assert nav["few"] == [[2, 1, 3, 4, 5], 2, True]
    assert nav["first"] == [[3, 997, 40, 7, 1], 3, True]
    assert nav["n"] == [1000, 2, 1, 1]
    assert nav["down"] == 997 and nav["end"] == [1000, True] and nav["click"] == 1
    assert nav["worse"] == [[3, 997], 3, True]
    assert nav["text"][0] == [997, 99, *range(990, 997), 998, 999]
    assert nav["num"][0][0] == 7 and nav["num"][1:] == [7, True]
    assert nav["none"] == ["맞는 질문이 없어요", True] and nav["back"] == [1000, False]
    # 검사 목록: 같은 검사는 한 줄로 묶고 20줄씩. 접힌 이전 검사는 지우지 않는다
    assert o["list"] == [
        ["가 v2이전 검사 2개", "나 v1", "가 v2"],
        20,
        "더 보기 (28줄 남음)",
        ["가 v2이전 검사 2개", "AI 채점", "완료", "3개", "67%", "–"],
        "중간에 멈춤",
        "a3",
        False,
        "none",
        "검사 1개를 정말 삭제할까요?",
        ["가 v2 · 질문 3개 · 정답률 67%"],
        "접혀 있는 이전 검사 2개는 지우지 않아요.",
        ["a3"],
        ["가 v2접기", "가 v2", "가 v2", "나 v1"],
        [0],
        [0, 1],
        False,
        [0],
        "1개 삭제",
        20,
        True,
        40,
        False,
        "더 보기 (8줄 남음)",
        0,
        ["전체 봇\n50개", "가\n4개", "나\n1개", "다\n45개"],
        ["나 v1"],
        [],
        False,
        "나",
        False,
        "",
        ["가 v2"],
        True,
        "67%",
        "가 v2",
        False,
        True,
        True,
        "80%",
        "80% · 90%",
        "–",
        "$0.0200",
    ]
    # 검사 목록: 줄 어디를 눌러도 그 결과가 열린다
    assert o["row"] == ["#checks", "#results", 1]
    # 어느 화면이든 제목이 같은 높이에서 시작하고, 오른쪽 버튼은 제목 줄 가운데에 온다
    assert len({h[1] for h in o["heads"]}) == 1, o["heads"]
    assert len({h[2] for h in o["heads"] if h[2]}) == 1, o["heads"]  # 설명 줄
    assert {h[3] for h in o["heads"]} == {1}, o["heads"]  # 왼쪽 선
    gaps = {h[4] for h in o["heads"]} - {
        None
    }  # 오른쪽 위 버튼: 구분선 바로 위, 같은 간격
    assert len(gaps) == 1 and gaps <= {10, 11, 12}, o["heads"]
    # 문서: 근거로 쓴 문서가 먼저 나오고, 다시 그릴 때 2,000개를 다시 세지 않는다 (세면 한 번에 0.3초씩 멈춤)
    assert o["docs"] == ["문서 7정답에 쓴 ", 0]
    # 문서: 고른 검사에 쓰인 것만, 문제 있는 것이 위로. 딴 검사의 문서(남)는 안 읽는다
    assert o["dRun"]["rows"] == [
        "없는 문서|정답에 쓴 질문 1개|이 PC에 없어요",
        "나|5쪽|정답에 쓴 질문 1개|못 읽는 쪽 1개 이 쪽을 쓴 질문 1개",
        "가|4쪽|정답에 쓴 질문 3개|모두 읽었어요",
        "남|2쪽|–|못 읽는 쪽 1개 이 쪽을 쓴 질문 0개",
    ]
    assert sorted(o["dRun"]["read"]) == ["data/가.pdf", "data/나.pdf", "data/남.pdf"]
    assert "질문 1개는" in o["dRun"]["none"]  # 문서에 없는 질문(trap)은 안 센다
    assert o["dRun"]["sel"] == "없는 문서" and "PC에 없어서 볼 수" in o["dRun"]["miss"]
    # 결과의 "정답 쪽" → 그 문서의 그 쪽. 누른 줄은 접히지 않는다
    assert o["dBad"][:2] == ["나", "4"] and "문서 탓일 수" in o["dBad"][2]
    assert o["dGood"][:2] == ["가", "3"] and "봇이 틀렸을" in o["dGood"][2]
    assert o["dMiss"][0] == "없는 문서" and "질문 d" in o["dMiss"][3]
    assert o["dOver"][0] == "가" and "99쪽이 없어요" in o["dOver"][3]
    assert o["dBad0"] and o["dGood0"]
    # 문서 추가: 취소하면 그대로, 넣으면 맨 위에 열리고 못 넣은 이유도 보인다
    assert o["dCancel"] == ""
    assert o["dAdd"][0].startswith("새것방금 추가") and o["dAdd"][2] == "새것"
    assert "<b>.pdf: PDF 파일이 아니에요" in o["dAdd"][1]
    # 쪽 찾기: 찾은 쪽이 오른쪽에도 뜨고, 찾기를 지워도, 글자를 키워도 고른 쪽이 목록에서 보인다. 두 머리 줄은 높이가 같다
    assert o["free"] == [
        "봇에 안 붙은 문서 1개 보기",
        True,
        True,
        1,
        "봇A",
        False,
        True,
    ]
    assert o["dBot"] == ["봇A", 0, 2, True, True]
    assert o["lk"] == [
        True,
        False,
        "안 쓴 것",
        5,
        "문서 폴더 f · PDF 1개 · 새 PDF는 알아서 나와요",
        "폴더 바꾸기",
        [
            "새것새로 생김",
            "안 쓴 것새로 생김이름이 같은 문서가 또 있어요 · 위치 f/b",
            "남",
            "안 쓴 것이름이 같은 문서가 또 있어요 · 위치 f/a",
        ],
        True,
        True,
        True,
        True,
        "문서 폴더 연결",
    ]
    assert o["dcg"] == [False, True, False]  # 쪽 번호 칸은 100쪽 넘는 문서에서만
    assert o["qch"] == [True, False, ["전체2", "바로 찾기1", "문서에 없는 것1"]]
    assert o["big"] == [
        True,
        "1200",
        True,
        True,
        True,
        True,
        "1200",
        "1800",
        "170",
    ]
    assert o["dFind"] == ["4", True, "4", True, True]
    assert o["dLine"] == ["12px"] * 4
    assert o["dOther"][0] == 1
    assert [x.split("|")[0] for x in o["dOther"][1]] == [
        "새것방금 추가",
        "남",
        "나",
        "가",
    ]
    # 눌렀을 때 테두리: 밝은 테마는 버튼 초록, 어두운 테마 둘은 형광 한 가지
    assert o["ring"] == {
        "light": ["solid rgb(31, 122, 77)"],
        "dark": ["solid rgb(198, 244, 50)"],
        "darkplus": ["solid rgb(232, 228, 217)"],
    }
    # 옵션 검색칸: 돋보기는 안내 글자가 아니라 배경 그림이라 커서와 겹치지 않는다
    assert o["find"] == [True, True, True]
    # 닫힌 목록은 위아래 · Home · End 키로 값이 바로 바뀌고, 못 고르는 줄은 건너뛴다
    assert o["keys"] in (None, [2, 2, 0, 2, 0, 4])
    # 왼쪽 메뉴: 접어도 아이콘이 위아래로 안 튄다. 로고와 첫 메뉴 사이는 메뉴끼리보다 넓다
    folded, a, b = o["side"]
    assert folded and len(a) == 9 and a == b
    assert a[1] - a[0] >= 1.4 * (a[2] - a[1]), a
    # 글자 선택: 글은 되고 버튼은 안 된다. 끌어서 골랐으면 줄이 안 열리고, 키보드(detail 0)로는 열린다
    assert o["pick"] == ["text", "none", "none", False, True]
    # 비교: 답이 길어도 화면은 그대로고 답 칸 안에서 스크롤된다. 목록과 답은 창 아래 끝까지 채운다
    assert o["fill"] == [True] * 6
    # 비교 점수: 정답률의 변화는 %p로 적고, 이전과 이후가 모두 0인 항목은 뺀다
    assert o["score"] == [
        "정답률 50% → 100% +50%p",
        "오답 1 → 0 -1",
        "바로 찾기 중 오답 1 → 0 -1",
    ]
    # 메뉴: 좁은 창에서는 접혀 있고, 펴면 본문을 밀지 않고 겹쳐 뜬다. 메뉴나 바깥을 누르면 접힌다. 넓히면 원래대로
    narrow, wide = o["menu"]
    assert narrow == [True, 56, False, 56, 236, True, True]
    assert wide == [False, True, "메뉴 펴기", 56]
    # 초록 막대는 누른 줄로 가고, 목록에 돌아와도 그 줄에 있다
    assert o["bar"] == [True, True] and o["bar2"] == [True, True]
    # 시험지: 긴 번호도 질문과 안 겹치고, 보통 길이는 한 줄
    assert [x[0] for x in o["over"]] == [True] * 3
    assert [x[1] for x in o["over"][:2]] == [1, 1]
    # 응답 대기: 값이 없으면 240초로 시작하면서 적고, 목록에 없는 값(90)도 그대로 보인다
    seconds = ["30초", "1분", "2분", "4분 (240초, 기본)", "10분"]
    assert o["w0"] == ["240", seconds]
    assert o["w90"] == ["90", [*seconds[:2], "1분 30초", *seconds[2:]]]
    assert o["wait"] == [240, 600] and o["w600"] == "600"
    assert o["wex"] == ["120", True]
    lim = o["lim"]
    assert {k: v[0] for k, v in lim.items() if v[0]} == {"5": "5", "5개": "5"}
    assert [k for k, v in lim.items() if v[1]] == ["0", "열 개", "-3", "2.5"]
    assert "40문항만 있어서 전부" in lim["99"][2] and "숫자로" in lim["0"][2]


# ── 검사 목록에서 지우기 (12/26): 폴더를 .trash로 옮길 뿐 지우지 않는다 ──
def _runs_api(tmp_path, *names):
    import types

    from ui.dashboard import WindowApi

    files = []
    for name in names:
        d = tmp_path / "data" / "runs" / name
        d.mkdir(parents=True)
        files.append(write(d, "verdicts.jsonl", [verdict("q1", "correct")]))
        write(
            d,
            "answers.jsonl",
            [{"questionId": "q1", "botVersion": "v1", "botAnswer": name}],
        )
    api = WindowApi()
    api._runner = types.SimpleNamespace(out_dir=None)
    api._sources = {
        "verdicts": files,
        "answers": [f.with_name("answers.jsonl") for f in files],
        "labels": None,
    }
    return api, tmp_path / "data" / "runs"


def _names(r):
    return [x["name"] for x in r["data"]["runs"]]


def test_검사를_골라_지우면_옮겨지고_목록에서_빠진다(tmp_path):
    from marker_cli import find_runs

    api, runs = _runs_api(tmp_path, "a", "b", "c")
    r = api.delete_runs([{"i": 0, "name": "a"}, {"i": 2, "name": "c"}])
    assert (r["n"], r["error"], _names(r)) == (2, None, ["b"])
    assert (runs / ".trash" / "a" / "answers.jsonl").is_file()
    assert [d.name for d in find_runs(runs)] == ["b"]


def test_지운_곳에_같은_이름이_있으면_번호를_붙인다(tmp_path):
    api, runs = _runs_api(tmp_path, "a")
    (runs / ".trash" / "a").mkdir(parents=True)
    assert api.delete_runs([{"i": 0, "name": "a"}])["n"] == 1
    assert (runs / ".trash" / "a-2" / "verdicts.jsonl").is_file()


def test_runs_밖의_파일과_이름이_어긋난_줄은_안_지운다(tmp_path):
    api, runs = _runs_api(tmp_path, "a")
    out = tmp_path / "밖"
    out.mkdir()
    f = write(out, "verdicts.jsonl", [verdict("q1", "correct")])
    api._sources["verdicts"].append(f)
    r = api.delete_runs([{"i": 1, "name": "밖"}])
    assert r["n"] == 0 and "data/runs 밖" in r["error"] and f.is_file()
    r = api.delete_runs([{"i": 0, "name": "b"}])
    assert r["n"] == 0 and "목록이 바뀌었어요" in r["error"]
    assert (runs / "a" / "verdicts.jsonl").is_file()


# ── 검사할 봇 고르기 · 봇 추가 (#346) ──
def test_봇_추가는_bots에_설정_파일을_만들고_목록에_바로_넣는다(tmp_path):
    from connect.http_bot import _parse, build_request
    from connect.run_ask import load_bot
    from ui.dashboard import add_bot

    dirs = ((tmp_path / "bots", False),)
    got = add_bot(
        {"name": " 보험 봇 ", "url": "http://localhost:8000/chat"}, dirs, tmp_path
    )
    f = tmp_path / "bots" / "보험-봇-v1.json"
    assert got["ok"] and got["full"] == str(f)
    assert [(b["name"], b["version"], b["full"]) for b in got["bots"]] == [
        ("보험 봇", "v1", str(f))
    ]
    assert json.loads(build_request(load_bot(f), "질문", {})[0]) == {"message": "질문"}

    form = {
        "name": "../../밖",
        "version": "v2",
        "url": "https://bot.test/ask",
        "question": "query",
        "answer": "data.reply",
        "key": "MY_BOT_KEY",
    }
    got = add_bot(form, dirs, tmp_path)
    bot = load_bot(Path(got["full"]))
    assert Path(got["full"]).parent == tmp_path / "bots"  # 이름으로 폴더를 못 벗어난다
    body, headers = build_request(bot, "질문", {"MY_BOT_KEY": "k"})
    assert json.loads(body) == {"query": "질문"}
    assert headers["Authorization"] == "Bearer k"
    raw = '{"data":{"reply":"답"}}'.encode()
    assert _parse(raw, bot["response"])["answer"] == "답"


def test_봇_추가는_이상한_값을_안_받고_있는_파일을_안_덮는다(tmp_path):
    from ui.dashboard import add_bot

    dirs = ((tmp_path / "bots", False),)
    ok = {"name": "a b", "url": "http://localhost:1/chat"}
    for bad in (
        None,
        {},
        {**ok, "name": " "},
        {**ok, "url": ""},
        {**ok, "url": "localhost:8000/chat"},
        {**ok, "url": "file:///c:/x"},
        {**ok, "url": "http://localhost:포트/"},
        {**ok, "url": "http://id:pw@localhost/"},
        {**ok, "name": "가" * 61},
    ):
        assert not add_bot(bad, dirs, tmp_path)["ok"], bad
    secret = add_bot({**ok, "key": "sk-secret-123"}, dirs, tmp_path)
    assert not secret["ok"] and "secret" not in secret["error"]
    assert not (tmp_path / "bots").exists()

    first = Path(add_bot(ok, dirs, tmp_path)["full"])
    before = first.read_bytes()
    assert not add_bot(ok, dirs, tmp_path)["ok"]  # 이름과 버전이 같은 봇
    second = add_bot({**ok, "name": "a-b"}, dirs, tmp_path)  # 파일 이름만 겹침
    assert Path(second["full"]).name == "a-b-v1-2.json"
    assert first.read_bytes() == before


def test_고른_봇은_번호가_밀려도_그_봇이다(tmp_path):
    from ui.dashboard import _picked_bot, add_bot, bot_options

    dirs = ((tmp_path / "bots", False),)
    url = "http://localhost:1/chat"
    mine = add_bot({"name": "나", "url": url}, dirs, tmp_path)["full"]
    add_bot({"name": "가", "url": url}, dirs, tmp_path)
    bots = bot_options(dirs, tmp_path)
    assert bots[0]["full"] != mine
    assert _picked_bot(bots, {"full": mine, "bot": "0"})["name"] == "나"
    with pytest.raises(ValueError):
        _picked_bot(bots, {"full": str(tmp_path / "없음.json"), "bot": "0"})


BOT_PICK_JS = """<script>addEventListener("load",()=>setTimeout(async()=>{DATA.keys.OPENAI_API_KEY=true;
 const o={},$=i=>document.getElementById(i),vis=e=>!!e.offsetParent&&getComputedStyle(e).visibility!=="hidden",B=(name,version,full)=>({name,version,full,file:full,path:"bots/"+full,url:"http://"+full,headers:[],example:false,profile:{}}),sent=[];
 const txt=()=>[...$("sBot").options].map(x=>x.textContent),two=[B("나","v1","b.json"),B("다","v1","c.json")];
 window.pywebview={api:{check_bot:f=>new Promise(ok=>o.reply=x=>{delete o.reply;ok(x)}),add_bot:async f=>{sent.push(f);return f.url==="x"?{ok:false,error:"주소 오류"}:{ok:true,full:"a.json",bots:[B("가","v1","a.json"),...two]}},save_timeout:async()=>({ok:true}),start_check:async x=>{o.start=x.full;return{ok:false,error:"-"}}}};
 DATA.setup.bots=two;$("sBot").innerHTML="";$("askBot").innerHTML="";location.hash="ask";route();$("askBot").value="1";location.hash="setup";route();dispatchEvent(new Event("pywebviewready"));
 o.list=txt();o.conn=[$("conn").open,$("conn").contains($("sUrl")),$("conn").contains($("sWait")),$("conn").contains($("sHead")),$("conn").contains($("sBot"))];
 o.req=[...document.querySelectorAll("#v-setup .form label .req,#bForm label .req")].filter(e=>vis(e)||e.closest("dialog")).map(e=>e.parentNode.childNodes[0].textContent.trim());
 $("bNew").click();o.open=$("bAdd").open;const F=$("bForm"),go=async u=>{F.elements.name.value="가";F.elements.url.value=u;F.requestSubmit();await new Promise(r=>setTimeout(r,20))};
 const tick=()=>new Promise(r=>setTimeout(r,20)),see=()=>[$("bMsg").textContent,$("bDet").textContent,$("bTry").disabled,F.querySelector("details").open,document.activeElement.name||""];
 $("bTry").click();o.wait=see().slice(0,3);o.reply({ok:false,error:"답을 못 읽었어요",field:"answer",detail:"{'reply'}"});await tick();o.miss=see();
 F.elements.answer.value="reply";F.elements.answer.dispatchEvent(new Event("input",{bubbles:true}));o.typed=see().slice(0,3);
 $("bTry").click();o.reply({ok:true,message:"연결됐어요",detail:"봇의 답: 네"});await tick();o.hit=[...see().slice(0,3),$("bMsg").className];
 $("bTry").click();F.elements.url.dispatchEvent(new Event("input",{bubbles:true}));o.reply({ok:true,message:"늦은 답"});await tick();o.late=see().slice(0,3);
 await go("x");o.bad=[$("bAdd").open,$("bMsg").textContent,F.elements.name.value];await go("http://a");
 o.added=[$("bAdd").open,txt(),$("sBotT").textContent,$("sUrl").textContent,$("askBot").selectedOptions[0].textContent];o.sent=Object.keys(sent[1]).sort();
 o.info=[$("sHead").textContent];DATA.setup.bots[0].headers=["Authorization"];DATA.setup.bots[0].keys=["MY_KEY"];setupFill();o.info.push($("sHead").textContent,document.querySelectorAll("#conn input").length);
 const S=$("sBot"),b=$("sBotB"),P=$("botPop"),key=k=>b.dispatchEvent(new KeyboardEvent("keydown",{key:k,bubbles:true,cancelable:true})),line=i=>P.children[i];
 key("ArrowDown");o.pick=[S.value,P.hidden,$("sUrl").textContent];b.click();o.pick.push(P.hidden,P.children.length,P.querySelectorAll(".bx").length);line(2).click();o.pick.push(S.value,P.hidden,$("sBotT").textContent);
 let left;window.pywebview.api.remove_bot=async f=>{o.gone=f;return left?{ok:true,bots:left}:{ok:false,error:"못 뺐어요"}};
 b.click();line(0).querySelector(".bx").click();o.x=[$("bxAsk").open,$("bxN").textContent,S.value,o.gone||""];$("bxYes").click();await tick();o.x.push($("bxAsk").open,$("bxM").textContent);
 left=two;$("bxYes").click();await tick();o.left=[$("bxAsk").open,txt(),$("sBotT").textContent,o.gone];
 b.click();key("Home");key("Delete");o.del=[$("bxAsk").open,$("bxN").textContent];left=[];$("bxYes").click();await tick();o.none=[$("sBotT").textContent,b.disabled,$("sGo").disabled];
 DATA.setup.bots=[B("많음","v1","m.json"),...two];$("sBot").innerHTML=botOpts();DATA.setup.bots=Array.from({length:40},(_,i)=>B("봇"+i,"v1",i+".json"));$("sBot").innerHTML=botOpts();setupFill();b.click();key("End");o.many=[P.scrollHeight>P.clientHeight,P.offsetHeight<=321,P.scrollTop>0];key("Escape");o.many.push(P.hidden);
 DATA.setup.bots=[B("가","v1","a.json"),...two];$("sBot").innerHTML=botOpts();setupFill();
 o.qm=[...document.querySelectorAll(".qm")].map(b=>b.closest(".tipw").previousElementSibling.textContent);
 {const P=$("qPv"),old=$("sQ").value,qs=DATA.questionSets,R=n=>Array.from({length:n},(_,i)=>({id:"q"+i,text:"질문"+i,gold:i?"답"+i:"",type:i?"short":"trap",pages:[],facts:[]}));DATA.questionSets=[{name:"가",path:"data/a.jsonl",dir:"data",n:9,rows:R(9)},{name:"나",path:"data/b.jsonl",dir:"data",n:2,rows:R(2)}];
  const see=v=>{$("sQ").value=v;setupFill();return[P.hidden,P.querySelector("b")?.textContent,[...P.querySelectorAll("li")].map(e=>[...e.children].map(c=>c.textContent).join("→"))]};o.pv=[see(""),see("data/b.jsonl"),see("data/a.jsonl")];
  {const L="가".repeat(260),W="긴 질문 ".repeat(60);DATA.questionSets=[{name:"긴",path:"data/l.jsonl",dir:"data",n:3,rows:[{id:"1",text:W,gold:L},{id:"2",text:L,gold:"300원"},{id:"3",text:"짧은 질문",gold:W}].map(r=>({...r,type:"short",pages:[],facts:[]}))}];see("data/l.jsonl");
   const b=P.getBoundingClientRect(),X=c=>[...P.querySelectorAll(c)].map(e=>e.getBoundingClientRect());o.lng=[new Set(X(".pq").map(r=>Math.round(r.left))).size,new Set(X(".pa").map(r=>Math.round(r.left))).size,[...X(".pq"),...X(".pa")].every(r=>r.right<=b.right&&r.height<60),X(".pq").every((r,i)=>r.right<=X(".pa")[i].left)]}
  DATA.questionSets=[{name:"가",path:"data/a.jsonl",dir:"data",n:9,rows:R(9)}];see("data/a.jsonl");P.querySelector("button").click();o.pv.push(location.hash,$("qsMeta").textContent);location.hash="setup";route();DATA.questionSets=qs;$("sQ").value=old;setupFill();await new Promise(r=>setTimeout(r,30))}
 {const P=$("qPop"),b=$("sQB"),old=$("sQ").value,qs=DATA.questionSets,api=window.pywebview.api,Q=(name,path,n)=>({name,path,dir:"data",n,rows:[{id:"1",text:"질문",gold:"답",type:"short",pages:[],facts:[]}]}),key=k=>b.dispatchEvent(new KeyboardEvent("keydown",{key:k,bubbles:true,cancelable:true})),t=()=>$("sQT").textContent;
  DATA.questionSets=[];$("sQ").value="";setupFill();o.qs=[[t(),b.disabled,$("sWhy").textContent]];
  DATA.questionSets=[Q("가","data/a.jsonl",3),Q("나","data/b.jsonl",10),...Array.from({length:30},(_,i)=>Q("다"+i,"data/c"+i+".jsonl",1))];setupFill();
  b.click();o.qs.push([P.children.length,P.scrollHeight>P.clientHeight,P.children[1].textContent,P.children[1].title,P.querySelectorAll(".bx").length]);P.children[1].click();o.qs.push([$("sQ").value,t(),b.title,P.hidden]);key("ArrowUp");o.qs.push(t());
  const A=async r=>{api.add_questions=async x=>(o.again=x,r);$("qNew").click();await tick()};
  await A(null);o.qa=[[$("sQh").textContent,$("sQ").value]];
  await A({ok:false,error:"x.jsonl은 넣지 못했어요",lines:["2번째 줄: <b>"]});o.qa.push([$("sQh").innerText,$("sQh").classList.contains("bad"),$("sQ").value]);
  await A({ok:false,clash:{name:"가",as:"가-2"}});o.qa.push([$("qxAsk").open,$("qxP").textContent.includes("가-2"),$("sQh").textContent]);
  api.add_questions=async x=>(o.again=x,{ok:true,path:"data/questions/가-2.jsonl",same:false,sets:[Q("가-2","data/questions/가-2.jsonl",5),...DATA.questionSets]});$("qxYes").click();await tick();o.qa.push([o.again,$("qxAsk").open,t(),$("sQh").textContent,$("sQh").classList.contains("bad"),$("sGo").disabled]);
  location.hash="questions";route();o.qa.push([$("qsMeta").textContent]);document.querySelectorAll("#qsets button")[2].click();DATA.questionSets=[...DATA.questionSets].reverse();drawQS();o.qa.push($("qsMeta").textContent);location.hash="setup";route();
  {const D=$("mkD"),docs=DATA.documents,I=(i,v)=>{$(i).value=v;$(i).dispatchEvent(new Event("input",{bubbles:true}))},sub=async()=>{$("mkOk").click();await tick()},m=()=>$("mkM").textContent,sentQ=[];
   api.write_questions=async(...a)=>(sentQ.push(JSON.parse(JSON.stringify(a))),{ok:true,path:"data/questions/새.jsonl",sets:[Q("새","data/questions/새.jsonl",2),...DATA.questionSets]});
   DATA.documents=[{name:"안내",path:"data/x/안내.pdf",dir:"data/x"}];DATA.questionSets=[Q("가","data/a.jsonl",3),Q("표","data/t.csv",1)];location.hash="questions";route();$("qsMake").click();
   o.mk=[[D.open,[...$("mkTo").options].map(x=>x.disabled),$("mkNL").hidden]];await sub();o.mk.push(m());I("mkN","새");await sub();o.mk.push(m());I("mkQ","질문1");await sub();o.mk.push(m());I("mkA","답1");I("mkP","3, 4쪽");$("mkMore").click();o.mk.push(m());I("mkS","안내");$("mkMore").click();
   o.mk.push([$("mkL").children.length,$("mkQ").value,$("mkOk").textContent]);I("mkQ","<b>질문2".repeat(40));I("mkA","답2");o.mk.push($("mkOk").textContent,sentQ.length);D.close();$("qsMake").click();o.mk.push([$("mkL").children.length,$("mkA").value]);
   $("mkMore").click();o.mk.push([D.scrollWidth<=D.clientWidth,$("mkL").querySelectorAll("b").length]);$("mkL").querySelector("[data-e='1']").click();o.mk.push([$("mkL").children.length,$("mkA").value]);await sub();
   o.mkS=sentQ.map(a=>[a[0],a[1],a[2].map(r=>[r.gold,r.source,r.pages])]);o.mk.push([D.open,$("qsMeta").textContent,$("sQ").value,$("qsAddM").textContent]);
   $("qsMake").click();$("mkTo").value="data/a.jsonl";$("mkTo").dispatchEvent(new Event("change"));o.mk.push([$("mkNL").hidden,$("mkL").children.length]);D.close();DATA.documents=docs;o.askGone=document.querySelector('.side a[data-v="ask"]').offsetParent===null;location.hash="setup";route()}
  DATA.questionSets=qs;$("sQ").value=old;setupFill();await new Promise(r=>setTimeout(r,30))}
 {const f=[...document.querySelectorAll("#setf>fieldset")];o.order=f.map(e=>e.querySelector("legend span").textContent)}
 o.judges=[!!$("sJudge"),$("sCmd").textContent.includes(" --judge m2")];
 {const b=$("pfTip").querySelector("button"),v=()=>getComputedStyle($("pfTipT")).display!=="none",esc=()=>document.dispatchEvent(new KeyboardEvent("keydown",{key:"Escape",bubbles:true})),wait=n=>new Promise(r=>setTimeout(r,n));document.activeElement.blur();o.tip=[v()];
  b.click();o.tip.push(v());b.click();o.tip.push(v());b.click();esc();o.tip.push(v());b.click();$("jgTip").querySelector("button").click();o.tip.push(v(),$("jgTip").classList.contains("on"));document.body.dispatchEvent(new PointerEvent("pointerdown",{bubbles:true}));o.tip.push($("jgTip").classList.contains("on"));
  $("pfTip").dispatchEvent(new MouseEvent("mouseenter"));await wait(200);o.tip.push(v());$("pfTip").dispatchEvent(new MouseEvent("mouseleave"));await wait(250);o.tip.push(v())}
 {const src=v=>{const e=document.querySelector(`[name=qsrc][value=${v}]`);e.checked=true;e.dispatchEvent(new Event("change"))},at=()=>["sKey","sGo","pf","pfTip"].map(i=>{const r=$(i).getBoundingClientRect();return[r.top,r.height]}).concat($("v-setup").scrollHeight,$("pfTipT").textContent).join();
  $("sQ").value="q.jsonl";setupFill();o.src=[[vis($("sQB")),vis($("qDocs")),$("sGo").disabled]];DATA.documents=Array.from({length:50},(_,i)=>({name:"문서"+i,path:"data/"+i+".pdf",dir:"data"}));o.start="";const p0=at();src("docs");await startCheck();o.still=[p0===at()];src("mine");$("sQ").value="";setupFill();const p1=at();src("docs");o.still.push(p1===at());$("sQ").value="q.jsonl";
  o.src.push([vis($("sQB")),vis($("qDocs")),$("sGo").disabled,$("qDocs").querySelector(".btn").disabled,o.start],$("qdL").querySelectorAll("input").length,document.querySelectorAll("#pf .dopt")[0].offsetParent!==null);
  $("qdL").querySelectorAll("input")[7].click();$("qdF").value="문서4";$("qdF").dispatchEvent(new Event("input"));o.src.push($("qdN").textContent,$("qdL").querySelectorAll("input").length);
  src("mine");o.src.push([vis($("sQB")),$("sQ").value,$("sGo").disabled,vis(document.querySelector("#pf .dopt"))])}
 await startCheck();DATA.setup.bots=[B("가","v1","a.json"),B("가","v1","d.json")];$("sBot").innerHTML=botOpts();o.twins=txt();
 const e=document.createElement("pre");e.id="measured";e.textContent=JSON.stringify(o);document.body.append(e)},300))</script>"""


@pytest.mark.skipif(not _chrome(), reason="크롬이 없음")
def test_검사할_봇은_이름과_버전만_보이고_추가하면_바로_골라진다(tmp_path):
    import html as h

    f = tmp_path / "p.html"
    page = render(_clarify_run(tmp_path))
    f.write_text(page.replace("</body>", BOT_PICK_JS + "</body>"), encoding="utf-8")
    r = subprocess.run(
        [
            _chrome(),
            "--headless=new",
            "--no-sandbox",
            "--disable-gpu",
            f"--user-data-dir={tmp_path / 'chrome'}",
            "--window-size=1320,900",
            "--virtual-time-budget=20000",
            "--dump-dom",
            f.as_uri(),
        ],
        capture_output=True,
        timeout=90,
    )
    dom = r.stdout.decode("utf-8", "replace")
    m = re.search(r'<pre id="measured">(.*?)</pre>', dom, re.S)
    assert m, r.stderr.decode("utf-8", "replace")[-800:]
    o = json.loads(h.unescape(m.group(1)))
    assert o["list"] == ["나 · v1", "다 · v1"]
    assert o["conn"] == [False, True, True, True, False]  # 연결 정보는 접혀 있다
    assert o["req"] == ["검사할 봇", "시험지", "이름", "봇 주소"]
    assert o["open"] is True and o["bad"] == [True, "주소 오류", "가"]
    # 연결 확인: 못 읽으면 고칠 칸을 펴서 커서를 놓고, 칸을 고치면 예전 결과와 늦게 온 결과는 버린다
    assert o["wait"] == ["봇의 답을 기다리고 있어요", "", True]
    assert o["miss"] == ["답을 못 읽었어요", "{'reply'}", False, True, "answer"]
    assert o["typed"] == ["", "", False] and o["late"] == ["", "", False]
    assert o["hit"] == ["연결됐어요", "봇의 답: 네", False, "smsg ok"]
    # 새 봇이 골라지고, 직접 묻기에서 고른 봇은 번호가 밀려도 그대로다
    names = ["가 · v1", "나 · v1", "다 · v1"]
    assert o["added"] == [False, names, "가 · v1", "http://a.json", "다 · v1"]
    assert o["sent"] == ["answer", "key", "name", "question", "url", "version"]
    assert o["start"] == "a.json"
    first3 = ["질문0→문서에 없음", "질문1→답1", "질문2→답2"]
    assert o["pv"][0][0] is True  # 안 고르면 미리보기도 없다
    assert o["pv"][1:3] == [
        [False, "질문 2개", first3[:2]],
        [False, "질문 9개", first3],
    ]
    assert o["pv"][3] == "#questions"
    # 긴 글 · 띄어쓰기 없는 글: 질문과 정답이 세로로 맞고, 칸을 안 넘고, 두 줄까지
    assert o["lng"] == [1, 1, True, True]
    # 시험지: 봇처럼 목록에서 고른다. 길면 그 안에서 스크롤하고, 경로는 올리면 보인다
    assert o["qs"] == [
        ["아직 시험지가 없어요", True, "시험지 추가를 눌러 파일을 넣어 주세요"],
        [32, True, "나 · 질문 10개", "data/b.jsonl", 0],
        ["data/b.jsonl", "나 · 질문 10개", "data/b.jsonl", True],
        "가 · 질문 3개",
    ]
    assert o["qa"][0] == ["", "data/a.jsonl"]  # 취소
    assert o["qa"][1] == [
        "x.jsonl은 넣지 못했어요\n2번째 줄: <b>",
        True,
        "data/a.jsonl",
    ]
    assert o["qa"][2] == [True, True, ""]
    assert o["qa"][3] == [
        True,
        False,
        "가-2 · 질문 5개",
        "시험지를 추가했어요",
        False,
        False,
    ]
    # 시험지 화면도 방금 넣은 것을 보여 주고, 목록 순서가 바뀌어도 보던 시험지는 그대로다
    assert o["qa"][4:] == [["data/questions/가-2.jsonl"], "data/b.jsonl"]
    assert o["order"] == ["봇", "채점", "질문"]
    # 질문 직접 쓰기: 빠진 칸을 알려 주고, 여러 개를 모아 한 번에 저장한다. 닫았다 열어도 적은 것이 남는다
    assert o["mk"] == [
        [True, [False, False, True], False],
        "새 시험지 이름을 적어 주세요",
        "질문을 적어 주세요",
        "정답을 적어 주세요",
        "쪽을 적으려면 근거 문서도 골라 주세요",
        [1, "", "1개 저장"],
        "2개 저장",
        0,
        [1, "답2"],
        [True, 0],
        [1, "답2"],
        [
            False,
            "data/questions/새.jsonl",
            "data/questions/새.jsonl",
            "질문 2개를 저장했어요. 새 검사에 이 시험지가 골라져 있어요",
        ],
        [True, 0],
    ]
    assert o["mkS"] == [["", "새", [["답1", "안내.pdf", [3, 4]], ["답2", "", []]]]]
    assert o["askGone"] is True  # 직접 묻기는 메뉴에서만 숨긴다
    assert o["qm"] == ["봇 설명서", "채점", "비교"]  # ?는 칸 이름이 아니라 제목 옆에만
    assert o["judges"] == [False, True]  # 채점기는 고르지 않는다 (#355)
    # ? 도움말: 누르면 고정되고 다시 누르거나 Esc · 바깥으로 닫힌다. 하나만 열린다. 올리면 보이고 벗어나면 닫힌다
    assert o["tip"] == [False, True, False, False, False, True, False, True, False]
    assert o["still"] == [True, True]  # 질문 방식을 바꿔도 다른 칸의 자리와 글은 그대로
    # 문서로 질문 만들기: 고르는 화면만 있고 만들기 · 검사 시작은 안 눌린다. 내 시험지로 돌아오면 그대로다
    assert o["src"] == [
        [True, False, False],
        [False, True, True, True, ""],
        30,
        True,
        "1개 골랐어요",
        11,
        [True, "q.jsonl", False, False],
    ]
    # 연결 정보: 보기만 하는 값은 입력칸이 아니다. 비밀번호는 이름만 나온다
    assert o["info"] == ["필요 없음", "MY_KEY (값은 안 보여요)", 0]
    # 목록: 닫힌 채 화살표로 바뀌고, 줄을 누르면 골라진다. x는 고르지 않고 물어본다
    assert o["pick"] == ["1", True, "http://b.json", False, 3, 3, "2", True, "다 · v1"]
    assert o["x"] == [True, "가 · v1", "2", "", True, "못 뺐어요"]
    assert o["left"] == [False, ["나 · v1", "다 · v1"], "다 · v1", "a.json"]
    assert o["del"] == [True, "나 · v1"]
    assert o["none"] == ["아직 봇이 없어요", True, True]
    assert o["many"] == [True, True, True, True]
    assert o["twins"] == ["가 · v1 (a.json)", "가 · v1 (d.json)"]


def test_연결_확인은_무엇을_고치면_되는지_알려_준다():
    from http.server import BaseHTTPRequestHandler, HTTPServer

    from ui.dashboard import check_bot

    class Bot(BaseHTTPRequestHandler):
        def do_POST(self):  # noqa: N802
            got = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            code, body = 200, {"answer": "네"}
            if self.path == "/reply":
                body = {"reply": "300원"}
            elif self.path == "/q" and "question" not in got:
                code = 422
            elif (
                self.path == "/key" and self.headers.get("Authorization") != "Bearer k"
            ):
                code = 401
            elif self.path == "/none":
                code = 404
            elif self.path == "/busy":
                code = 503
            raw = b"<html>" if self.path == "/web" else json.dumps(body).encode()
            self.send_response(code)
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def log_message(self, *args):
            pass

    server = HTTPServer(("127.0.0.1", 0), Bot)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    root = f"http://127.0.0.1:{server.server_address[1]}"

    def go(path, **more):
        return check_bot({"url": root + path, **more}, env={"MY_KEY": "k"})

    try:
        ok = go("/chat")  # 이름을 아직 안 적었어도 된다
        assert ok["ok"] and ok["detail"] == "봇의 답: 네"
        miss = go("/reply")
        assert miss["field"] == "answer" and "300원" in miss["detail"]
        assert go("/reply", answer="reply")["ok"]
        assert go("/q")["field"] == "question" and go("/q", question="question")["ok"]
        assert go("/key")["field"] == "key" and go("/key", key="MY_KEY")["ok"]
        assert go("/key", key="NO_KEY")["field"] == "key"
        assert go("/none")["field"] == go("/web")["field"] == "url"
        assert "잠시 뒤" in go("/busy")["error"]
    finally:
        server.shutdown()
        server.server_close()
    assert "연결할 수 없어요" in go("/chat")["error"]  # 꺼진 봇
    assert not check_bot({"url": "localhost"})["ok"] and not check_bot(None)["ok"]


def test_봇을_빼도_파일은_남고_최근에_쓴_봇이_위로_온다(tmp_path):
    import types

    from ui.dashboard import WindowApi, add_bot, bot_options

    builtin = _bot_file(tmp_path / "repo")
    before = builtin.read_bytes()
    dirs = ((tmp_path / "repo", False), (tmp_path / "bots", False))
    url = "http://localhost:1/chat"
    for name in ("가", "나"):
        assert add_bot({"name": name, "url": url}, dirs, tmp_path)["ok"]
    api = WindowApi()
    api._runner = types.SimpleNamespace(
        bots_dir=dirs,
        here=types.SimpleNamespace(base=tmp_path),
        start=lambda opts: {"ok": opts["go"]},
    )

    def names():
        return [b["name"] for b in bot_options(dirs, tmp_path)]

    assert names() == ["나", "가", "연습봇"]  # 방금 추가한 봇부터, 안 쓴 봇은 뒤에
    got = api.start_check({"full": str(builtin), "go": True})
    assert [b["name"] for b in got["bots"]] == names() == ["연습봇", "나", "가"]
    ga = next(b for b in bot_options(dirs, tmp_path) if b["name"] == "가")
    assert "bots" not in api.start_check({"full": ga["full"], "go": False})
    assert names()[0] == "연습봇"  # 시작하지 못한 검사는 쓴 것이 아니다

    # 내가 넣은 봇: 파일을 .trash로. 같은 이름을 다시 넣고 빼도 앞의 파일을 안 덮는다
    raw = Path(ga["full"]).read_bytes()
    assert api.remove_bot(ga["full"])["ok"] and names() == ["연습봇", "나"]
    assert add_bot({"name": "가", "url": url + "2"}, dirs, tmp_path)["ok"]
    assert api.remove_bot(ga["full"])["ok"]
    trash = tmp_path / "bots" / ".trash"
    assert sorted(f.name for f in trash.iterdir()) == ["가-v1-2.json", "가-v1.json"]
    assert (trash / "가-v1.json").read_bytes() == raw
    # 들어 있는 봇: 팀 파일이라 그대로 두고 목록에서만 뺀다
    got = api.remove_bot(str(builtin))
    assert [b["name"] for b in got["bots"]] == names() == ["나"]
    assert builtin.read_bytes() == before
    # 목록에 없는 파일은 안 건드리고, 순서 파일이 깨져도 목록은 뜬다
    other = _bot_file(tmp_path / "밖")
    assert not api.remove_bot(str(other))["ok"] and other.exists()
    (tmp_path / "bots" / ".list-state").write_text("{", encoding="utf-8")
    assert sorted(names()) == ["나", "연습봇"]


def test_중간에_멈춘_검사를_알아본다(tmp_path):
    from ui.dashboard import cut_short

    v = tmp_path / "verdicts.jsonl"
    assert cut_short(v)  # 화면에서 멈추면 report.json이 안 생긴다
    for stopped, want in ((None, False), ("연달아 실패", True)):
        (tmp_path / "report.json").write_text(
            json.dumps({"stopped": stopped}), encoding="utf-8"
        )
        assert cut_short(v) is want
    assert not cut_short(tmp_path / "m2_run1.jsonl")  # 폴더 없이 준 판정 파일
