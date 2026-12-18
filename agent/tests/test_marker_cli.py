"""`marker` 명령 (#233): run · ui가 한 줄 흐름 · 개발자 화면을 부르고, ui는 결과 폴더를 알아서 찾는다.

LLM · 창은 열지 않는다 (ui는 --out으로 파일만).
"""

import json
import os

from marker_cli import find_runs, main, ui_args
from ui.dashboard import build


def make_run(root, name, version="m0", mtime=0):
    d = root / name
    d.mkdir(parents=True)
    verdict = {
        "questionId": "q1",
        "botName": "fake",
        "botVersion": "v1",
        "id": "q1",
        "version": "v1",
        "type": "short",
        "verdict": "grounded",
        "reason": "같음",
        "flags": [],
    }
    (d / "verdicts.jsonl").write_text(json.dumps(verdict) + "\n", encoding="utf-8")
    answer = {  # run_ask가 남기는 칸 (질문 번호 · 봇 · 버전이 두 이름으로 다 있음)
        "questionId": "q1",
        "botName": "fake",
        "botVersion": "v1",
        "id": "q1",
        "version": "v1",
        "question": "질문?",
        "answer": "답",
    }
    (d / "answers.jsonl").write_text(
        json.dumps(answer, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    (d / "report.json").write_text(
        json.dumps({"markerVersion": version}), encoding="utf-8"
    )
    os.utime(d / "verdicts.jsonl", (mtime, mtime))
    return d


def test_폴더를_안_주면_결과_폴더를_최신_순으로_전부(tmp_path):
    old = make_run(tmp_path, "bot-old", mtime=1_000)
    new = make_run(tmp_path, "bot-new", mtime=2_000)
    (tmp_path / "빈폴더").mkdir()
    assert find_runs(tmp_path) == [new, old]
    args = ui_args(["--no-window"], tmp_path)
    assert args[:2] == [str(new / "verdicts.jsonl"), str(old / "verdicts.jsonl")]
    assert args[2:] == [
        "--answers",
        str(new / "answers.jsonl"),
        str(old / "answers.jsonl"),
        "--no-window",
    ]


def test_폴더를_주면_그_안의_판정_답_파일을_찾는다(tmp_path):
    d = make_run(tmp_path, "one")
    assert ui_args([str(d)], tmp_path / "없음") == [
        str(d / "verdicts.jsonl"),
        "--answers",
        str(d / "answers.jsonl"),
    ]


def test_판정_파일을_직접_주면_그대로_넘긴다(tmp_path):
    f = tmp_path / "m2_run1.jsonl"
    assert ui_args([str(f), "--answers", "a.jsonl"], tmp_path) == [
        str(f),
        "--answers",
        "a.jsonl",
    ]


def test_결과_폴더는_폴더_이름과_채점기_이름으로_보인다(tmp_path):
    a = make_run(tmp_path, "bot-v1-20261218", version="m2")
    b = make_run(tmp_path, "bot-v1-20261217", version="m0")
    data = build(
        [a / "verdicts.jsonl", b / "verdicts.jsonl"],
        [a / "answers.jsonl", b / "answers.jsonl"],
        env={},
    )
    assert [(r["name"], r["markerVersion"]) for r in data["runs"]] == [
        ("bot-v1-20261218", "m2"),
        ("bot-v1-20261217", "m0"),
    ]
    assert data["answersFile"] == "answers.jsonl"


def test_marker_ui는_결과_폴더로_화면_파일을_만든다(tmp_path):
    d = make_run(tmp_path, "one", version="m2")
    out = tmp_path / "dash.html"
    assert main(["ui", str(d), "--out", str(out)]) == 0
    assert '"name": "one"' in out.read_text(encoding="utf-8")


def test_결과_폴더가_없으면_알려_준다(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr("pipeline.run.RUNS_DIR", tmp_path / "없음")
    assert main(["ui"]) == 1
    assert "결과 폴더가 없어요" in capsys.readouterr().err


def test_모르는_명령이면_사용법을_보여_준다(capsys):
    assert main(["뭐지"]) == 2
    assert "marker run" in capsys.readouterr().err
    assert main([]) == 0


def test_부품_폴더는_레포면_agent_설치본이면_marker_agent(tmp_path):
    import pytest
    from marker_cli import find_agent_dir

    repo = tmp_path / "repo" / "agent"
    (repo / "pipeline").mkdir(parents=True)
    assert find_agent_dir(repo) == (repo, True)

    site = tmp_path / "site-packages"
    (site / "marker_agent" / "pipeline").mkdir(parents=True)
    assert find_agent_dir(site) == (site / "marker_agent", False)

    with pytest.raises(SystemExit, match="부품을 못 찾았어요"):
        find_agent_dir(tmp_path / "빈곳")
