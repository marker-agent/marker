"""새 개발자 화면(work.html)이 쓰는 값과 주소 (#389). LLM은 부르지 않는다."""

import base64
import importlib.util
import json
import re
import shutil
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest
from ui import dashboard
from ui.dashboard import WORK, _answer, build, render

KEY = {"questionId": "q1", "botName": "연습봇", "botVersion": "v1"}


def _lines(path, *rows):
    path.write_text(
        "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows),
        encoding="utf-8",
    )
    return path


@pytest.fixture
def run(tmp_path):
    """지어낸 결과 폴더 하나: 판정 · 답 · 원인 · report.json."""
    d = tmp_path / "연습봇-v1-20270101-100000"
    d.mkdir()
    verdict = _lines(
        d / "verdicts.jsonl",
        {
            **KEY,
            "verdict": "contradiction",
            "judge": "llm",
            "reason": "금액이 다르다",
            "m1": {"model": "채점모델", "input_tokens": 90, "output_tokens": 10},
            "detail": {"rule": {"grade": "오답", "reason": "300원이 없음"}},
        },
    )
    answer = _lines(
        d / "answers.jsonl",
        {**KEY, "question": "얼마예요?", "answer": "350원", "llm": "봇모델"},
    )
    (d / "report.json").write_text(
        json.dumps({"questionSet": "연습", "startedAt": "2027-01-01T10:00:00+09:00"}),
        encoding="utf-8",
    )
    return SimpleNamespace(dir=d, verdict=verdict, answer=answer)


def test_트레이스와_실행_정보에_쓸_값이_실린다(run):
    got = build([run.verdict], run.answer)["runs"][0]
    it = got["items"][0]
    assert (got["questionSet"], got["startedAt"][:10]) == ("연습", "2027-01-01")
    assert it["rule"] == {"grade": "오답", "reason": "300원이 없음"}
    assert (it["model"], it["botModel"], it["tokens"]) == ("채점모델", "봇모델", 100)
    assert it["cause"] is None  # 원인 분석을 안 돌린 결과


def test_원인은_결과_폴더의_cause_jsonl에서_읽고_깨진_파일은_넘어간다(run):
    f = _lines(run.dir / "cause.jsonl", {**KEY, "cause": "misused", "sure": True})
    cause = build([run.verdict], run.answer)["runs"][0]["items"][0]["cause"]
    assert (cause["cause"], cause["sure"]) == ("misused", True)
    f.write_text('{"questionId": "q1", "bot', encoding="utf-8")
    assert build([run.verdict], run.answer)["runs"][0]["items"][0]["cause"] is None


def test_새_화면에도_자료가_한_번만_들어간다(run):
    html = render(build([run.verdict], run.answer), WORK)
    assert dashboard.PLACEHOLDER not in html
    assert html.count("<script>") == html.count("</script>") == 1


def test_주소는_화면_둘과_목록에_있는_원문뿐이다(tmp_path, monkeypatch):
    (tmp_path / "data").mkdir()
    (tmp_path / "비밀.pdf").write_bytes(b"%PDF-")
    monkeypatch.setattr(dashboard, "_places", lambda: SimpleNamespace(base=tmp_path))

    def page(old):
        return "예전" if old else "새"

    assert _answer("/", page)[2].decode() == "새"
    assert _answer("/old", page)[2].decode() == "예전"
    assert _answer("/.env", page)[0] == 404
    assert _answer("/page?path=a.pdf", page)[2].startswith(b'{"error"')
    for where in ("/page", "/find"):
        got = json.loads(_answer(f"{where}?path=비밀.pdf&n=1&q=a", page)[2])
        assert "error" in got
    assert _answer("/page.png?path=비밀.pdf&n=1", page)[0] == 404
    assert _answer("/page?path=비밀.pdf&n=한쪽", page)[0] == 404


@pytest.mark.skipif(
    importlib.util.find_spec("pymupdf") is None,
    reason="PyMuPDF가 없음 (선택 설치 --extra pymupdf)",
)
def test_원문_쪽은_그림과_정답_자리를_주고_단위_없는_숫자는_안_칠한다(tmp_path):
    import pymupdf

    (tmp_path / "data").mkdir()
    with pymupdf.open() as doc:
        page = doc.new_page()
        page.insert_text((72, 72), "deposit 300kg")
        page.insert_text((72, 100), "1. list")
        doc.save(tmp_path / "data" / "a.pdf")
    got = dashboard.document_page("data/a.pdf", 1, "1, 300kg", "", tmp_path)
    assert (got["n"], got["image"], got["words"]) == (1, True, ["300kg"])
    assert dashboard.page_image("data/a.pdf", 1, tmp_path)[:4] == b"\x89PNG"
    assert dashboard.page_image("data/a.pdf", 2, tmp_path) is None
    assert "1쪽까지" in dashboard.document_page("data/a.pdf", 2, base=tmp_path)["error"]


def test_새_평가에_넣은_파일은_종류대로_들어간다(tmp_path):
    base, src = tmp_path / "base", tmp_path / "src"
    src.mkdir()
    pdf = src / "약관.pdf"
    pdf.write_bytes(b"%PDF-1.4\n%%EOF")
    sheet = _lines(src / "연습.jsonl", {"id": "a", "text": "얼마?", "gold_answer": "1"})
    note = src / "메모.docx"
    note.write_bytes(b"x")

    got = dashboard.take_files([pdf, sheet, note], base)
    assert got["docs"] == ["data/약관.pdf"]
    assert got["set"] == "data/questions/연습.jsonl"
    assert got["errors"] == [
        "PDF와 테스트 케이스 파일(엑셀 · CSV · JSONL)만 넣을 수 있어요."
    ]
    assert [s["n"] for s in got["sets"]] == [1]

    # 이름이 같은 다른 파일은 덮어쓰지 않고 새 이름으로
    _lines(sheet, {"id": "a", "text": "다른 질문?", "gold_answer": "2"})
    again = dashboard.take_files([sheet], base)
    assert again["set"] == "data/questions/연습-2.jsonl"
    assert "얼마?" in (base / got["set"]).read_text(encoding="utf-8")


def test_끌어다_놓은_파일은_이름만_쓰고_폴더_밖에_적지_않는다(tmp_path):
    api = dashboard.WindowApi()
    api._runner = SimpleNamespace(here=SimpleNamespace(base=tmp_path / "base"))
    data = base64.b64encode(b"%PDF-1.4\n%%EOF").decode()
    got = api.drop_files([{"name": "../../밖.pdf", "data": data}])
    assert got["docs"] == ["data/밖.pdf"]
    assert not (tmp_path / "밖.pdf").exists()


def test_중간에_멈춘_평가도_시험지_이름과_시작_시각이_나온다(run):
    (run.dir / "report.json").unlink()
    (run.dir / "times.json").write_text(
        json.dumps({"startedAt": "2027-01-01T10:00:00", "questionSet": "연습"}),
        encoding="utf-8",
    )
    got = build([run.verdict], run.answer)["runs"][0]
    assert (got["cut"], got["questionSet"]) == (True, "연습")
    assert got["startedAt"] == "2027-01-01T10:00:00"


def test_검토에서_뺀_것은_빠지고_고친_것만_바뀐다():
    rows = [
        {"id": "a", "text": "하나?", "gold_answer": "1"},
        {"id": "b", "question": "둘?", "gold_answer": "2", "goldFacts": [{}]},
        {"id": "c", "text": "없는 것?", "type": "trap"},
    ]
    assert dashboard.picked_rows(rows) == rows
    # 창에서 오는 줄 번호는 글자다 (JSON)
    got = dashboard.picked_rows(rows, [0], {"1": {"text": " 둘이에요? ", "gold": "22"}})
    assert got == [{"id": "b", "question": "둘이에요?", "gold_answer": "22"}, rows[2]]
    assert rows[1]["question"] == "둘?"  # 원래 줄은 그대로
    for cut, edits in [([0, 1, 2], None), ([], {"0": {"gold": " "}})]:
        with pytest.raises(ValueError):
            dashboard.picked_rows(rows, cut, edits)


def test_고친_평가는_원래_질문_파일을_안_건드린다(tmp_path):
    base = tmp_path / "base"
    (base / "data").mkdir(parents=True)
    f = _lines(
        base / "data" / "연습.jsonl",
        {"id": "a", "text": "하나?", "gold_answer": "1"},
        {"id": "b", "text": "둘?", "gold_answer": "2"},
    )
    raw = f.read_bytes()
    bot = {"name": "연습봇", "version": "v1", "url": "http://127.0.0.1:9/chat"}
    (tmp_path / "bots").mkdir()
    bot_file = _lines(tmp_path / "bots" / "b.json", bot)
    here = SimpleNamespace(base=base, runs_dir=base / "data" / "runs")
    runner = dashboard.CheckRunner(tmp_path / "bots", here=here)
    opts = {"full": str(bot_file), "questions": "data/연습.jsonl", "judge": "m0"}

    cmd, _ = runner.command(opts)
    assert cmd[cmd.index("--questions") + 1] == str(f)  # 안 고치면 그 파일 그대로
    cmd, _ = runner.command({**opts, "cut": [0], "edits": {"1": {"gold": "3"}}})
    asked = Path(cmd[cmd.index("--questions") + 1])
    assert asked != f and asked.stem == "연습"  # 이름이 같아야 이전 평가와 견준다
    assert dashboard.read_jsonl(asked) == [
        {"id": "b", "text": "둘?", "gold_answer": "3"}
    ]
    assert (runner.meta["total"], f.read_bytes()) == (1, raw)
    assert [s["name"] for s in dashboard.question_sets(base)] == ["연습"]


def _xlsx(path, rows):
    """엑셀이 만드는 것과 같은 모양의 아주 작은 파일. 글은 공유 문자열, 숫자는 그대로, 빈 칸은 뺀다."""
    import zipfile

    main = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
    rel = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
    shared, body = [], ""
    for r, row in enumerate(rows, 1):
        body += f'<row r="{r}">'
        for c, v in enumerate(row):
            ref = f'r="{chr(65 + c)}{r}"'
            if isinstance(v, str):
                body += f'<c {ref} t="s"><v>{len(shared)}</v></c>'
                shared.append(f"<si><t>{v}</t></si>")
            elif v is not None:
                body += f"<c {ref}><v>{v}</v></c>"
        body += "</row>"
    with zipfile.ZipFile(path, "w") as z:
        z.writestr(
            "xl/workbook.xml",
            f'<workbook {main} xmlns:r="{rel}"><sheets><sheet name="a" sheetId="1" r:id="rId1"/></sheets></workbook>',
        )
        z.writestr(
            "xl/_rels/workbook.xml.rels",
            '<Relationships><Relationship Id="rId1" Target="worksheets/sheet1.xml"/></Relationships>',
        )
        z.writestr("xl/sharedStrings.xml", f"<sst {main}>{''.join(shared)}</sst>")
        z.writestr(
            "xl/worksheets/sheet1.xml",
            f"<worksheet {main}><sheetData>{body}</sheetData></worksheet>",
        )
    return path


def test_엑셀은_CSV로_바꿔_넣고_빈_칸_자리를_지킨다(tmp_path):
    src = _xlsx(
        tmp_path / "질문.xlsx",
        [["질문", "메모", "정답"], ["요금은?", None, 300], ["며칠?", "가", "3일"]],
    )
    got = dashboard.take_files([src], tmp_path / "base")
    assert got["errors"] == [] and got["set"] == "data/questions/질문.csv"
    text = (tmp_path / "base" / got["set"]).read_text(encoding="utf-8-sig")
    assert text.splitlines() == [
        "text,메모,gold_answer",
        "요금은?,,300",
        "며칠?,가,3일",
    ]

    bad = tmp_path / "가짜.xlsx"
    bad.write_bytes(b"x")
    got = dashboard.take_files([bad], tmp_path / "base")
    assert got["set"] is None and "읽지 못했어요" in got["errors"][0]


def test_풀면_너무_큰_엑셀은_안_연다(tmp_path, monkeypatch):
    src = _xlsx(tmp_path / "큰.xlsx", [["질문"], ["가" * 500]])
    monkeypatch.setattr(dashboard, "XLSX_MAX", 300)
    with pytest.raises(ValueError, match="너무 커요"):
        dashboard.xlsx_to_csv(src)


def test_사용법_그림은_따로_내려준다():
    status, kind, body = _answer("/guide", lambda old: "")
    assert (status, kind) == (200, "text/html; charset=utf-8")
    assert body.decode("utf-8").count("<template") == 3


def test_예전_화면으로_나가는_링크가_없다():
    assert 'href="/old' not in dashboard.WORK.read_text(encoding="utf-8")


def _api(base, tmp_path, *runs):
    here = SimpleNamespace(base=base, runs_dir=base / "data" / "runs")
    api = dashboard.WindowApi()
    api._runner = dashboard.CheckRunner(tmp_path / "bots", here=here)
    api._sources = {
        "verdicts": [r.verdict for r in runs],
        "answers": [r.answer for r in runs],
        "labels": None,
    }
    return api


def test_판정이_없는_질문도_목록에_남는다(run):
    """정답 없는 질문 · 봇 오류 · 멈춰서 못 채점한 질문이 사라지거나 오답에 섞이지 않게."""
    _lines(
        run.answer,
        {**KEY, "questionId": "q0", "question": "정답이 없어요"},
        {**KEY, "question": "얼마예요?", "error": "연결하지 못했어요"},
        {
            **KEY,
            "questionId": "q9",
            "question": "멈춤",
            "gold_answer": "9",
            "answer": "9",
        },
    )
    items = dashboard.build([run.verdict], [run.answer])["runs"][0]["items"]
    assert [(i.get("skipped"), i["error"]) for i in items] == [
        ("no_gold", None),
        (None, "연결하지 못했어요"),
        ("stopped", None),
    ]
    summary = dashboard.build([run.verdict], [run.answer])["runs"][0]["summary"]
    assert summary["n"] == 1  # 점수를 세는 수는 그대로


def test_판정이_한_줄도_없으면_결과가_있다고_안_한다(run):
    runner = dashboard.CheckRunner(
        None, here=SimpleNamespace(base=run.dir, runs_dir=run.dir)
    )
    runner.out_dir, runner.proc = run.dir, SimpleNamespace(poll=lambda: 1)
    assert runner.status()["hasResult"]
    run.verdict.write_text("", encoding="utf-8")
    assert not runner.status()["hasResult"]
    runner.proc = SimpleNamespace(poll=lambda: 0)  # 정답 없는 질문뿐인 평가
    assert runner.status()["hasResult"]


def test_엑셀의_퍼센트와_날짜는_보이는_대로_읽는다(tmp_path):
    import zipfile

    f = _xlsx(tmp_path / "a.xlsx", [["질문"], [0.75], [46023], [46023.5], [0.1 + 0.2]])
    main = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
    with zipfile.ZipFile(f) as z:
        files = {n: z.read(n) for n in z.namelist()}
    sheet = files["xl/worksheets/sheet1.xml"].decode()
    for cell, style in (("A2", 1), ("A3", 2), ("A4", 3), ("A5", 4)):
        sheet = sheet.replace(f'r="{cell}"', f'r="{cell}" s="{style}"')
    files["xl/worksheets/sheet1.xml"] = sheet
    files["xl/styles.xml"] = (
        f'<styleSheet {main}><numFmts><numFmt numFmtId="164" formatCode="yyyy&quot;년&quot; m h:mm"/>'
        '<numFmt numFmtId="165" formatCode="0.0&quot;days&quot;"/></numFmts><cellXfs><xf/><xf numFmtId="9"/>'
        '<xf numFmtId="14"/><xf numFmtId="164"/><xf numFmtId="165"/></cellXfs></styleSheet>'
    )
    with zipfile.ZipFile(f, "w") as z:
        for n, body in files.items():
            z.writestr(n, body)
    assert dashboard.xlsx_to_csv(f).decode().split() == [
        "text",
        "75%",
        "2026-01-01",
        "2026-01-01",
        "12:00",
        "0.3",
    ]


def test_검토하는_사이에_바뀐_파일은_새로_읽고_시작하지_않는다(tmp_path):
    base = tmp_path / "base"
    (base / "data").mkdir(parents=True)
    f = _lines(base / "data" / "연습.jsonl", {"id": "a", "text": "하나?"})
    (tmp_path / "bots").mkdir()
    bot = {"name": "연습봇", "version": "v1", "url": "http://127.0.0.1:9/chat"}
    full = str(_lines(tmp_path / "bots" / "b.json", bot))
    api = _api(base, tmp_path)
    mark = dashboard.question_sets(base)[0]["mark"]
    _lines(f, {"id": "z", "text": "새 질문?"}, {"id": "a", "text": "하나?"})
    opts = {"full": full, "questions": "data/연습.jsonl", "judge": "m0", "mark": mark}
    got = api.start_check({**opts, "cut": [0]})
    assert (got["ok"], got["error"]) == (False, dashboard.CHANGED)
    assert got["sets"][0]["n"] == 2 and got["sets"][0]["mark"] != mark
    assert api._runner.proc is None


def test_끝난_평가를_두_번_읽어도_기록은_하나다(run, tmp_path):
    api = _api(tmp_path, tmp_path)
    api._runner.out_dir = run.dir
    api.reload_with_last()
    assert len(api.reload_with_last()["runs"]) == 1


def test_답에_태그가_있어도_화면_코드가_안_끊긴다():
    html = dashboard.render({"a": "<!-- <script> </script>"}, dashboard.WORK)
    assert "<!-- <script>" not in html and "\\u003c!-- \\u003cscript>" in html


def test_연습봇으로_평가하면_꺼진_연습봇을_켠다(tmp_path, monkeypatch):
    from marker_cli import demo

    made = []
    server = SimpleNamespace(serve_forever=lambda: None)
    monkeypatch.setattr(demo, "make_server", lambda: made.append(1) or server)
    api = _api(tmp_path, tmp_path)
    other = _lines(tmp_path / "o.json", {"url": "http://127.0.0.1:9/chat"})
    mine = _lines(tmp_path / "m.json", {"url": f"http://127.0.0.1:{demo.PORT}/chat"})
    api._wake_demo(str(other))
    api._wake_demo(None)
    assert made == []
    api._wake_demo(str(mine))
    api._wake_demo(str(mine))
    assert made == [1]


def test_쪽을_숫자_하나로_적어도_읽고_한국어_칸_이름_CSV도_받는다(tmp_path):
    base = tmp_path / "base"
    (base / "data").mkdir(parents=True)
    _lines(base / "data" / "a.jsonl", {"id": "a", "text": "하나?", "gold_pages": 3})
    assert dashboard.question_sets(base)[0]["rows"][0]["pages"] == [3]
    assert dashboard.picked_rows([{"id": "a", "gold_pages": 3}])[0]["gold_pages"] == [3]
    sheet = tmp_path / "b.csv"
    sheet.write_bytes("질문,정답,쪽\r\n둘?,2,4\r\n".encode("cp949"))
    got = dashboard.add_questions(sheet, base)
    row = next(s for s in got["sets"] if s["name"] == "b")["rows"][0]
    assert (row["text"], row["gold"], row["pages"]) == ("둘?", "2", [4])


def test_응답_대기를_비우면_기본값으로_돌아간다(tmp_path):
    base, bots = tmp_path / "base", tmp_path / "base" / "bots"
    bots.mkdir(parents=True)
    bot = {"name": "a", "version": "v1", "url": "http://127.0.0.1:9/", "timeout_sec": 9}
    f = _lines(bots / "a.json", bot)
    full = next(b["full"] for b in dashboard.bot_options(bots, base))
    assert dashboard.save_timeout(full, 0, bots, base)["ok"] is False
    assert dashboard.save_timeout(full, None, bots, base) == {"ok": True}
    assert "timeout_sec" not in json.loads(f.read_text(encoding="utf-8"))


def test_스스로_멈춘_평가는_까닭과_못_물어본_수를_준다(run):
    """봇 주소 · 키 문제로 멈추면 무엇을 고쳐야 하는지 결과 화면에서 보여야 한다."""
    assert dashboard.stop_note(run.verdict) == {}
    (run.dir / "report.json").write_text(
        json.dumps({"stopped": "fatal: 봇이 401", "summary": {"notAsked": 2}}),
        encoding="utf-8",
    )
    assert dashboard.stop_note(run.verdict) == {"why": "봇이 401", "left": 2}


def test_봇이_모두_실패해도_끝까지_했는지와_까닭을_안다(run):
    """답이 하나도 없으면 report.json이 없어서 times.json의 end로 안다."""
    (run.dir / "report.json").unlink()
    assert dashboard.cut_short(run.verdict)  # 사람이 멈춤
    lines = ["⚠️ 중간에 멈췄어요: 봇이 5번 이어서 실패함"]
    times = run.dir / "times.json"
    times.write_text(json.dumps({"end": dashboard._end_of(lines, run.dir, 4)}), "utf-8")
    assert dashboard.cut_short(run.verdict)
    want = {"why": "봇이 5번 이어서 실패함", "left": 3}
    assert dashboard.stop_note(run.verdict) == want
    times.write_text(json.dumps({"end": dashboard._end_of([], run.dir, 1)}), "utf-8")
    assert not dashboard.cut_short(run.verdict)


def test_정답이_숫자여도_화면과_채점이_안_멈춘다(run, tmp_path):
    _lines(run.answer, {**KEY, "question": "몇 살?", "gold_answer": 90, "answer": "90"})
    got = dashboard.build([run.verdict], [run.answer])["runs"][0]["items"][0]
    assert got["gold"] == "90"
    assert dashboard.picked_rows([{"id": "a", "gold_answer": 90}])[0] == {
        "id": "a",
        "gold_answer": "90",
    }
    f = tmp_path / "빈줄.jsonl"
    f.write_text('\n{"id": "a", "text": "하나?", "gold_answer": 1}\n', "utf-8")
    assert dashboard.is_question_file(f)


@pytest.mark.parametrize(
    ("value", "look", "shown"),
    [
        ("0.0010416666667", "mm:ss", "1:30"),
        ("0.375", "[h]:mm", "9:00"),
        ("1.25", "[h]:mm", "30:00"),
        ("0.3958449074", "h:mm:ss", "9:30:01"),
        ("46023.5", "yyyy-mm-dd h:mm", "2026-01-01 12:00"),
        ("12", "", "12"),
    ],
)
def test_엑셀의_시간은_서식대로_읽는다(value, look, shown):
    assert dashboard._as_shown(value, look, False) == shown


def test_머리칸의_줄바꿈이_가짜_질문이_되지_않고_날짜로_바뀐_쪽은_막는다(tmp_path):
    base = tmp_path / "base"
    f = tmp_path / "a.csv"
    f.write_text('질문,"정답\n(필수)",쪽\r\n하나?,1,3\r\n', "utf-8", newline="")
    got = dashboard.add_questions(f, base)
    assert [(r["text"], r["gold"]) for r in got["sets"][0]["rows"]] == [("하나?", "1")]
    f.write_text("질문,정답,쪽\n둘?,1,2026-12-15\n", "utf-8")
    assert "날짜로 바뀌어" in dashboard.add_questions(f, base)["lines"][0]


def test_page_names_do_not_clash_with_window_library():
    """pywebview는 답을 돌려줄 때마다 화면에서 `var value` · `var keys`를 만든다.

    화면 맨 바깥에 같은 이름의 const · let이 있으면 문법 오류가 나서, 창의 모든 기능이 답을 못 받고 멈춘다.
    브라우저로 연 화면에서는 드러나지 않아 이름으로 막는다."""
    page = WORK.read_text(encoding="utf-8")
    assert not re.search(r"^(const|let|class) (value|keys)\b", page, re.M)


@pytest.mark.skipif(not shutil.which("node"), reason="node가 없음")
def test_every_button_has_its_own_action(tmp_path):
    """단추 이름이 겹치면 나중 것이 이긴다. "다음 쪽"(go)이 "평가 실행"(go)으로 바뀐 적이 있다."""
    script = tmp_path / "acts.cjs"
    script.write_text(
        """
const s = require("fs").readFileSync(process.argv[2], "utf8");
const grab = (from) => {
  let i = s.indexOf(from) + from.length - 1, deep = 0, j = i;
  for (; ; j++) { if (s[j] === "{") deep++; if (s[j] === "}" && !--deep) break; }
  return s.slice(i, j + 1);
};
const any = new Proxy({}, { has: () => true, get: () => () => {} });
const names = (text) => Object.keys(Function("any", `with(any){return (${text})}`)(any));
const a = names(grab("const ACTS={")), b = names(grab("Object.assign(H,{acts:{"));
const used = [...s.matchAll(/data-k="([a-zA-Z0-9]+)/g), ...s.matchAll(/\\bb\\("([a-zA-Z0-9]+)/g)];
const all = new Set([...a, ...b]);
console.log(JSON.stringify({
  twice: a.filter((x) => b.includes(x)),
  lost: [...new Set(used.map((m) => m[1]))].filter((x) => !all.has(x)),
  count: all.size,
}));
""",
        encoding="utf-8",
    )
    r = subprocess.run(
        ["node", str(script), str(WORK)],
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    got = json.loads(r.stdout)
    assert got["count"] > 40, got
    assert got["twice"] == [] and got["lost"] == [], got


@pytest.mark.skipif(not shutil.which("node"), reason="node가 없음")
def test_수정_요청은_틀린_답만_원인별로_묶고_정답을_박아_넣지_말라고_한다(tmp_path):
    page = WORK.read_text(encoding="utf-8")
    need = (
        "KIND",
        "NAMES",
        "CAUSES",
        "plain",
        "kind",
        "no",
        "uniq",
        "docKey",
        "pagesOf",
        "causeOf",
    )
    lines = [re.search(rf"(?m)^const {n}=.*$", page).group(0) for n in need]
    block = page[
        page.index("/** 원인마다 먼저 볼 곳") : page.index("/** 복사하고 단추에")
    ]
    items = [
        {"question": "맞은 질문", "verdict": "grounded", "cause": {"cause": "misused"}},
        {
            "question": "조사 안 한 질문",
            "verdict": "partial",
            "missingPoints": ["기한"],
        },
        {
            "question": "틀린 질문",
            "verdict": "contradiction",
            "gold": "15일",
            "goldSource": "약관.pdf",
            "goldPages": [3],
            "cause": {"cause": "misused", "sure": True, "reason": "보고도 다르게 답함"},
            "answer": "30일이에요 [3]",
            "answerMarks": [["30일", "extra"], ["이에요 [3]", None]],
            "sources": [
                {"source": "약관", "page": 3, "text": "환급 15일 이내\n청구 30일 이내"},
                {"source": "약관", "page": 8, "text": "안 쓴 글"},
                {"source": "약관", "page": 9, "text": "인용한 글"},
            ],
        },
    ]
    items = [{"missingPoints": [], "sources": [], "goldPages": [], **i} for i in items]
    script = tmp_path / "fix.js"
    script.write_text(
        "\n".join(lines)
        + "\nconst DATA={setup:{notes:{'보험 봇 v1':'코드는 bots/ins'}}};const S={run:{bot:{full:'보험 봇 v1'},items:"
        + json.dumps(items, ensure_ascii=False)
        + "}};\n"
        + block
        + "\nconsole.log(JSON.stringify([fixAll(S.run),fixOne(S.run.items[2])]))",
        encoding="utf-8",
    )
    got = subprocess.run(
        ["node", str(script)], capture_output=True, encoding="utf-8", check=True
    )
    every, one = json.loads(got.stdout)
    assert "맞은 질문" not in every.split("전에 맞았던 질문 (고친")[0]
    assert "질문 3개로 평가했더니 2개" in every
    assert every.index("## 근거 오용 1개") < every.index("## 원인을 조사하지 않음 1개")
    assert "그대로 적지 마세요" in every and "그대로 적지 마세요" in one
    assert "[1] 약관 3쪽 (정답이 있는 쪽)\n환급 15일 이내" in one
    assert "[3] 약관 9쪽 (봇이 인용함)\n인용한 글" in one and "안 쓴 글" not in one
    assert '이 줄에 있어요: "청구 30일 이내". 정답 값과 가까운 줄' in one
    assert "코드는 bots/ins" in one and "제 답을 기다려 주세요" in one
    assert "- 맞은 질문" in one.split("전에 맞았던 질문 (고친")[1]
    assert "undefined" not in every + one and "null" not in every + one


def test_봇_메모는_이름으로_찾고_비우면_지운다(tmp_path):
    assert dashboard.bot_notes(tmp_path) == {}
    assert (
        dashboard.save_note("봇 v1", " 코드는 bots/a ", tmp_path)["text"]
        == "코드는 bots/a"
    )
    assert dashboard.bot_notes(tmp_path) == {"봇 v1": "코드는 bots/a"}
    assert not dashboard.save_note("봇 v1", "가" * 501, tmp_path)["ok"]
    dashboard.save_note("봇 v1", "", tmp_path)
    assert dashboard.bot_notes(tmp_path) == {}
