"""비교를 compare.html로 저장 (#299)."""

import json
import re
import subprocess
import sys
import types

import pytest
from test_dashboard import _chrome, _jl, verdict
from ui.compare_file import change, render_compare, rows
from ui.dashboard import WindowApi, build, render


def _pair(i, before, after, **more):
    side = lambda v, text: {"verdict": v, "answer": text, "reason": f"이유 {text}"}
    return {
        "id": i,
        "type": "short",
        "question": f"질문 {i}",
        "gold": "정답",
        "before": side(before, "전"),
        "after": side(after, "후"),
        **more,
    }


PAIRS = [
    _pair("q1", "grounded", "contradiction"),
    _pair("q2", "missed", "grounded"),
    _pair("q3", "partial", "partial", type="trap"),
    _pair("q4", "contradiction", "hallucination"),
    _pair("q5", None, None),
]
RUN = {"name": "run-a", "bot": "봇 v1", "judge": "m2", "modified": "12/23 11:00"}


def test_바뀐_방향과_점수를_센다():
    assert [change(p) for p in PAIRS] == ["worse", "better", "etc", "bad", "etc"]
    table = {name: (x, y) for name, x, y, *_ in rows(PAIRS)}
    assert table["정답률"] == (20, 20) and table["오답"] == (2, 2)
    assert table["부분"] == (1, 1) and table["판정 실패"] == (1, 1)
    assert table["짧은 질문 중 오답"] == (2, 2)


def test_파일_하나로_열리고_남의_글은_글자로만_보인다():
    bad = _pair("q6", "grounded", "contradiction", question="<script>alert(1)</script>")
    html = render_compare(
        {
            "a": RUN,
            "b": {**RUN, "name": "run-b", "bot": "봇 v2"},
            "pairs": [*PAIRS, bad],
        }
    )
    assert "<script" not in html and "&lt;script&gt;" in html
    assert not re.search(
        r"(?:src|href)=|url\(|@import", html
    )  # 밖에서 받아 오는 것 없음
    assert "회사 밖으로 보낼 때" in html and "AI 채점" in html and "m2" not in html
    assert "나빠진 질문 2개" in html and "좋아진 질문 1개" in html
    assert "둘 다 바뀌어서" not in html
    with pytest.raises(ValueError):
        render_compare({"a": RUN, "b": RUN, "pairs": []})


def _api(tmp_path, monkeypatch, picked):
    fake = types.SimpleNamespace(FileDialog=types.SimpleNamespace(SAVE=30))
    monkeypatch.setitem(sys.modules, "webview", fake)
    api = WindowApi()
    api._runner = types.SimpleNamespace(
        runs_dir=tmp_path, here=types.SimpleNamespace(base=tmp_path)
    )
    api._window = types.SimpleNamespace(create_file_dialog=lambda *a, **k: picked)
    return api


def test_저장할_곳을_고르면_쓰고_취소하면_안_쓴다(tmp_path, monkeypatch):
    data = {"a": RUN, "b": RUN, "pairs": PAIRS}
    assert _api(tmp_path, monkeypatch, None).save_compare(data) is None
    out = tmp_path / "compare.html"
    r = _api(tmp_path, monkeypatch, (str(out),)).save_compare(data)
    assert r == {"ok": True, "path": str(out)}
    assert out.read_text(encoding="utf-8").startswith("<!DOCTYPE html>")
    r = _api(tmp_path, monkeypatch, (str(out),)).save_compare({"a": RUN})
    assert r["ok"] is False


SAVE_JS = """<script>addEventListener("load",async()=>{let sent=null;const o={},b=document.getElementById("cSave");
 location.hash="compare";await new Promise(r=>setTimeout(r,200));o.browser=b.disabled;
 window.pywebview={api:{save_compare:async d=>{sent=d;return{ok:true,path:"C:/x/compare.html"}}}};dispatchEvent(new Event("pywebviewready"));
 o.window=b.disabled;b.click();await new Promise(r=>setTimeout(r,100));o.sent=sent;o.msg=document.getElementById("cSaveM").textContent;
 const e=document.createElement("pre");e.id="measured";e.textContent=JSON.stringify(o);document.body.append(e)})</script>"""


@pytest.mark.skipif(not _chrome(), reason="크롬이 없음")
def test_화면의_버튼이_고른_두_결과를_넘긴다(tmp_path):
    import html as h

    a = {
        "questionId": "q1",
        "botName": "bot-a",
        "botVersion": "v1",
        "question": "언제예요?",
        "answer": "답",
        "gold_answer": "정답",
    }
    _jl(tmp_path / "answers.jsonl", [a])
    runs = []
    for name, v in (("new", "grounded"), ("old", "contradiction")):
        (tmp_path / name).mkdir()
        runs.append(tmp_path / name / "verdicts.jsonl")
        _jl(runs[-1], [verdict("q1", v)])
    f = tmp_path / "p.html"
    page = render(build(runs, tmp_path / "answers.jsonl"))
    f.write_text(page.replace("</body>", SAVE_JS + "</body>"), encoding="utf-8")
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
    assert o["browser"] is True and o["window"] is False  # 창에서만 저장할 수 있다
    [p] = o["sent"]["pairs"]
    assert (p["before"]["verdict"], p["after"]["verdict"]) == (
        "contradiction",
        "grounded",
    )
    assert p["question"] == "언제예요?" and p["gold"] == "정답"
    assert "저장했어요: C:/x/compare.html" in o["msg"]
    assert "좋아진 질문 1개" in render_compare(o["sent"])  # 넘긴 그대로 파일이 된다
