"""한 줄 흐름(#157): 질문 파일 → 가짜 봇 → 채점 → 리포트까지 한 번에. LLM은 부르지 않는다."""

import json
from datetime import datetime

import pytest
from judge.llm import Reply
from pipeline.report import _fact_parts, _html, _number_parts, build_report, render_html
from pipeline.run import DEFAULT_JUDGE, JUDGES, main

QUESTIONS = [
    {
        "id": "q1",
        "type": "short",
        "text": "신청 기한은 며칠인가요?",
        "gold_answer": "30일",
        "gold_source": "안내.pdf",
        "gold_pages": [3],
    },
    {
        "id": "q2",
        "type": "short",
        "text": "수수료는 얼마인가요?",
        "gold_answer": "5,000원",
        "gold_source": "안내.pdf",
        "gold_pages": [4],
    },
    {
        "id": "q3",
        "type": "trap",
        "text": "주차장은 몇 층인가요?",
        "gold_answer": "",
        "gold_source": "",
        "gold_pages": [],
    },
]
OK = (
    200,
    {
        "answer": "신청 기한은 30일입니다.",
        "sources": [{"source": "안내.pdf", "page": 3, "chunk_id": "c1"}],
        "llm": "fake",
    },
)
BAD = (
    200,
    {"answer": "수수료는 **9,000원**이에요. <script>alert(1)</script>", "sources": []},
)
TRAP = (200, {"answer": "자료에 없는 내용입니다.", "sources": []})


@pytest.fixture
def files(tmp_path):
    def make(url, questions=QUESTIONS):
        (tmp_path / "bot.json").write_text(
            json.dumps({"name": "fake", "version": "v1-public", "url": url}),
            encoding="utf-8",
        )
        (tmp_path / "q.jsonl").write_text(
            "\n".join(json.dumps(q, ensure_ascii=False) for q in questions),
            encoding="utf-8",
        )
        return [
            "--bot",
            str(tmp_path / "bot.json"),
            "--questions",
            str(tmp_path / "q.jsonl"),
            "--out-dir",
            str(tmp_path / "out"),
            "--judge",
            "m0",  # 기본(m2)은 LLM을 불러서, 규칙 흐름 테스트는 m0로 고정
        ]

    return make


def go(args):
    return main(args, sleep=lambda s: None)


def load(tmp_path):
    return json.loads((tmp_path / "out" / "report.json").read_text(encoding="utf-8"))


def test_질문부터_리포트까지_한_번에(files, fake_bot, tmp_path):
    bot = fake_bot([OK, BAD, TRAP])
    assert go(files(bot.url)) == 0
    assert len(bot.requests) == 3

    verdicts = [
        json.loads(x)
        for x in (tmp_path / "out" / "verdicts.jsonl")
        .read_text(encoding="utf-8")
        .splitlines()
    ]
    assert [v["verdict"] for v in verdicts] == [
        "grounded",
        "hallucination",
        "unknown_ok",
    ]

    s = load(tmp_path)["summary"]
    assert (s["judged"], s["correct"], s["partial"], s["wrong"], s["missed"]) == (
        3,
        2,
        0,
        1,
        0,
    )
    assert s["correctRate"] == 0.667 and s["wrongRate"] == 0.333

    html = (tmp_path / "out" / "report.html").read_text(encoding="utf-8")
    assert "67%" in html and "고칠 답 1개" in html and "맞은 답 2개" in html
    assert (
        "<script>" not in html and "&lt;script&gt;" in html and "<b>9,000원</b>" in html
    )  # 봇 답이 코드로 실행되지 않게


def test_같은_폴더로_다시_돌리면_다시_묻지_않고_결과도_같다(files, fake_bot, tmp_path):
    bot = fake_bot([OK, BAD, TRAP])
    args = files(bot.url)
    go(args)
    first = load(tmp_path)
    assert go(args) == 0
    assert len(bot.requests) == 3
    assert {**load(tmp_path), "startedAt": 0} == {**first, "startedAt": 0}


def test_limit을_줄이면_전에_받은_답이_섞이지_않는다(files, fake_bot, tmp_path):
    args = files(fake_bot([OK, BAD, TRAP]).url)
    go(args)
    assert go([*args, "--limit", "1"]) == 0
    r = load(tmp_path)
    assert r["summary"]["total"] == r["summary"]["judged"] == 1


def test_봇이_한_번도_답하지_못하면_리포트를_만들지_않는다(
    files, fake_bot, tmp_path, capsys
):
    assert go(files(fake_bot([(500, {})]).url)) == 1
    assert not (tmp_path / "out" / "report.html").exists()
    assert "한 번도 답하지 못해서" in capsys.readouterr().err


def test_중간에_멈추면_받은_답까지_채점하고_알려_준다(files, fake_bot, tmp_path):
    assert go(files(fake_bot([OK, (401, {})]).url)) == 1
    r = load(tmp_path)
    assert (
        r["stopped"] and r["summary"]["judged"] == 1 and r["summary"]["notAsked"] == 2
    )
    assert "중간에 멈췄어요" in (tmp_path / "out" / "report.html").read_text(
        encoding="utf-8"
    )


def test_봇이_실패한_질문은_모른다고_함으로_센다(files, fake_bot, tmp_path):
    assert go(files(fake_bot([OK, (200, "JSON 아님"), TRAP]).url)) == 0
    s = load(tmp_path)["summary"]
    assert s["botFailed"] == 1 and s["missed"] == 1 and s["judged"] == 3


def test_정답이_없는_질문은_점수에서_빼고_수를_적는다(files, fake_bot, tmp_path):
    qs = [
        QUESTIONS[0],
        {"id": "q9", "type": "short", "text": "담당 부서는 어디인가요?"},
    ]
    assert go(files(fake_bot([OK, BAD]).url, qs)) == 0
    s = load(tmp_path)["summary"]
    assert s["judged"] == 1 and s["notJudged"] == 1 and s["correctRate"] == 1.0


def test_봇_설정이나_질문_파일이_없으면_알려_준다(files, tmp_path, capsys):
    args = files("http://127.0.0.1:9/chat", [])
    assert go(args) == 1
    assert "질문이 없어요" in capsys.readouterr().err
    assert go(["--bot", str(tmp_path / "없음.json"), *args[2:]]) == 1
    assert "봇 설정을 읽지 못했어요" in capsys.readouterr().err


def test_점수는_부분을_반으로_센다():
    verdicts = ["grounded", "partial", "contradiction", "missed"]
    answers = [
        {"id": i, "question": "질문", "answer": "답", "gold_answer": "정답"}
        for i in range(4)
    ]
    rows = [
        {"questionId": i, "verdict": v, "reason": "", "flags": []}
        for i, v in enumerate(verdicts)
    ]
    r = build_report(
        {"name": "b", "version": "v1"},
        answers,
        answers,
        rows,
        question_set="s",
        marker_version="m0",
        started=datetime(2026, 12, 11),
    )
    s = r["summary"]
    assert (s["correctRate"], s["score"], s["wrongRate"]) == (0.25, 0.375, 0.5)
    assert render_html(r).index('class="missed"><div') < render_html(r).index(
        'class="partial"><div'
    )  # 고칠 것이 먼저


def test_핵심값만_색칠하고_남의_태그는_글자로_둔다():
    out = _html(
        _fact_parts("<i>30일</i> 안에, 130일은 아니고 5,000원", ["30일"], ["5,000원"])
    )
    assert out == (
        '&lt;i&gt;<mark class="hit">30일</mark>&lt;/i&gt; 안에, 130일은 아니고 '
        '<mark class="miss">5,000원</mark>'
    )


def test_리포트에서_빠진_핵심값은_정답에_빨강으로_보인다(files, fake_bot, tmp_path):
    go(files(fake_bot([OK, BAD, TRAP]).url))
    html = (tmp_path / "out" / "report.html").read_text(encoding="utf-8")
    assert (
        '<mark class="miss">5,000원</mark>' in html
        and '<mark class="hit">30일</mark>' in html
    )


def _report_html(marker, verdict, gold="7월 1일부터 12월 31일까지", answer=None):
    a = {
        "id": "q1",
        "question": "언제예요?",
        "answer": answer or "1월 1일부터 6월 30일까지예요[1].",
        "gold_answer": gold,
    }
    v = {"questionId": "q1", "verdict": "contradiction", "reason": "", "flags": []}
    return render_html(
        build_report(
            {"name": "b", "version": "v1"},
            [a],
            [a],
            [{**v, **verdict}],
            question_set="s",
            marker_version=marker,
            started=datetime(2026, 12, 23),
        )
    )


def test_m2는_숫자_대조가_찾은_곳을_칠하고_후보라고_적는다():
    grep = [
        {"kind": "missing", "text": "7월 1일"},
        {"kind": "missing", "text": "12월 31일"},
        {"kind": "extra", "text": "1월 1일"},
        {"kind": "extra", "text": "6월 30일"},
    ]
    html = _report_html("m2", {"detail": {"grep": grep}})
    for day in ("7월 1일", "12월 31일"):
        assert f'<mark class="miss">{day}</mark>' in html
    for day in ("1월 1일", "6월 30일"):
        assert f'<mark class="extra">{day}</mark>' in html
    assert "숫자 · 날짜가 다른 곳" in html and "꼭 틀린 답은 아니에요" in html
    assert "핵심값</span>" not in html  # m0 색 설명이 섞이지 않게


@pytest.mark.parametrize(
    "marker, verdict", [("m1", {}), ("m2", {"detail": {"grep": []}})]
)
def test_칠할_게_없으면_색_설명도_없다(marker, verdict):
    html = _report_html(marker, verdict)
    assert "<mark" not in html and 'class="key"' not in html


def test_숫자_색칠은_통째로_맞는_값만():
    out = _html(_number_parts("1월 1일, 1,000원, 1개 <b> 1 [1]", ["1"], "extra"))
    assert out == '1월 1일, 1,000원, 1개 &lt;b&gt; <mark class="extra">1</mark> [1]'
    out = _html(
        _number_parts(
            "2017년 1월 1일 뒤, 2017년은 ’21년과", ["2017년", "’21년"], "miss"
        )
    )
    assert out == (
        '2017년 1월 1일 뒤, <mark class="miss">2017년</mark>은 '
        '<mark class="miss">’21년</mark>과'
    )


def test_채점_안내_문구는_채점기에_맞게():
    rule, ai = "규칙으로만 채점해서 판정이", "AI가 채점해서 판정이"
    m0 = _report_html("m0", {})
    assert rule in m0 and ai not in m0
    for marker in ("m1", "m2"):
        html = _report_html(marker, {})
        assert ai in html and rule not in html


# ── 채점 고르기 --judge (#231). LLM은 가짜 심판 ──────────────────────


class FakeJudge:
    """받은 프롬프트를 남기고 정해 둔 판정을 돌려주는 가짜 LLM 심판."""

    def __init__(self, verdict="grounded"):
        self.verdict, self.calls = verdict, []

    def __call__(self, messages, fmt):
        self.calls.append(messages)
        return Reply(
            json.dumps(
                {"verdict": self.verdict, "reason": "가짜", "missingPoints": []}
            ),
            100,
            10,
        )


def with_judge(args, name):
    i = args.index("--judge")
    return [*args[: i + 1], name, *args[i + 2 :]]


def test_기본_채점은_m2이고_m3도_표에_한_줄만_더하면_된다():
    assert DEFAULT_JUDGE == "m2"
    assert list(JUDGES) == ["m0", "m1", "m2"]


@pytest.mark.parametrize("name, grep", [("m1", False), ("m2", True)])
def test_m1_m2는_LLM으로_채점하고_결과_폴더_모양은_같다(
    files, fake_bot, tmp_path, name, grep
):
    chat = FakeJudge()
    args = with_judge(files(fake_bot([OK, BAD, TRAP]).url), name)
    assert main(args, sleep=lambda s: None, chat=chat) == 0
    assert len(chat.calls) == 3  # 함정 질문도 채점

    out = tmp_path / "out"
    verdicts = [
        json.loads(x)
        for x in (out / "verdicts.jsonl").read_text(encoding="utf-8").splitlines()
    ]
    assert [v["verdict"] for v in verdicts] == ["grounded"] * 3
    assert all(("grep" in v["m1"]["setup"]) == grep for v in verdicts)
    # m2는 grep 경고 · 규칙 판정을 detail에. 형광펜 칸은 m1 · m2 모두, 맞은 답은 빈 목록
    assert ("grep" in verdicts[0]["detail"]) == grep
    assert all(v["detail"]["highlights"] == [] for v in verdicts)
    assert json.loads((out / "verdicts.config.json").read_text(encoding="utf-8"))[
        "prompts"
    ]

    r = load(tmp_path)
    assert r["markerVersion"] == name and r["summary"]["correct"] == 3
    assert (out / "report.html").exists()


def test_m2로_다시_돌리면_이미_채점한_답은_LLM에_다시_묻지_않는다(
    files, fake_bot, tmp_path
):
    args = with_judge(files(fake_bot([OK, BAD, TRAP]).url), "m2")
    main(args, sleep=lambda s: None, chat=FakeJudge())
    again = FakeJudge()
    assert main(args, sleep=lambda s: None, chat=again) == 0
    assert again.calls == []


def test_판정_실패가_있어도_리포트는_만들고_점수에서_뺀다(files, fake_bot, tmp_path):
    # 고를 수 없는 판정을 계속 내면 판정 검사에 두 번 걸려 판정 실패(verdict null)
    args = with_judge(files(fake_bot([OK, BAD, TRAP]).url), "m2")
    assert main(args, sleep=lambda s: None, chat=FakeJudge("없는판정")) == 0
    s = load(tmp_path)["summary"]
    assert s["judged"] == 0 and s["notJudged"] == 3


def test_LLM_채점인데_키가_없으면_묻기_전에_알려_준다(
    files, fake_bot, tmp_path, capsys, monkeypatch
):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.setattr("dotenv.load_dotenv", lambda *a, **k: None)
    bot = fake_bot([OK, BAD, TRAP])
    assert main(with_judge(files(bot.url), "m2"), sleep=lambda s: None) == 1
    assert bot.requests == []
    assert "OPENAI_API_KEY" in capsys.readouterr().err


def test_같은_폴더를_다른_채점기로_이어_쓰면_멈춘다(files, fake_bot, tmp_path, capsys):
    args = files(fake_bot([OK, BAD, TRAP]).url)
    go(args)  # m0 판정이 verdicts.jsonl에 있음
    assert main(with_judge(args, "m2"), sleep=lambda s: None, chat=FakeJudge()) == 2
    assert "멈춤" in capsys.readouterr().err


def test_m2에서_봇이_실패한_답은_LLM에_안_보내고_m0처럼_모른다고_함(
    files, fake_bot, tmp_path
):
    replies = [OK, (200, "JSON 아님"), TRAP]  # 두 번째 질문은 봇 실패
    chat = FakeJudge()
    args = with_judge(files(fake_bot(replies).url), "m2")
    assert main(args, sleep=lambda s: None, chat=chat) == 0
    assert len(chat.calls) == 2  # 봇 실패 1문항은 LLM을 안 부름
    m2 = load(tmp_path)["summary"]
    assert m2["botFailed"] == 1 and m2["missed"] == 1 and m2["judged"] == 3

    # 같은 폴더로 다시 돌려도 봇 실패 줄 때문에 설정 불일치로 멈추지 않는다.
    # 실패했던 질문은 다시 묻고, 이번엔 답을 받아서 그 하나만 LLM이 채점한다
    again = FakeJudge()
    assert main(args, sleep=lambda s: None, chat=again) == 0
    assert len(again.calls) == 1 and load(tmp_path)["summary"]["botFailed"] == 0

    # m0와 봇 실패 · 모른다고 함 숫자가 같다
    m0_dir = tmp_path / "m0"
    m0_args = [
        *files(fake_bot(replies).url)[:-4],
        "--out-dir",
        str(m0_dir),
        "--judge",
        "m0",
    ]
    assert go(m0_args) == 0
    m0 = json.loads((m0_dir / "report.json").read_text(encoding="utf-8"))["summary"]
    assert (m0["botFailed"], m0["missed"]) == (m2["botFailed"], m2["missed"])


# ── 받는 대로 채점 (marker ui 실시간 화면) ──


@pytest.mark.parametrize("name", ["m0", "m2"])
def test_답을_받을_때마다_판정이_한_줄씩_쌓인다(
    files, fake_bot, tmp_path, monkeypatch, name
):
    import pipeline.run as pr

    seen = []
    real = pr.ask_all

    def spy(bot, questions, out, *, sleep, on_row, classify=None):
        def row(r):
            on_row(r)
            f = tmp_path / "out" / "verdicts.jsonl"
            seen.append(len(f.read_text(encoding="utf-8").splitlines()))

        return real(bot, questions, out, sleep=sleep, on_row=row, classify=classify)

    monkeypatch.setattr(pr, "ask_all", spy)
    chat = FakeJudge()
    args = with_judge(files(fake_bot([OK, BAD, TRAP]).url), name)
    assert main(args, sleep=lambda s: None, chat=chat) == 0
    assert seen == [1, 2, 3]
    assert len(chat.calls) == (3 if name == "m2" else 0)  # LLM을 두 번 부르지 않음


def test_바로_채점하다_LLM이_막히면_그만두고_끝에_한_번에_채점한다(
    files, fake_bot, tmp_path
):
    from judge.llm import LLMFatal

    class Flaky(FakeJudge):
        fails = 1

        def __call__(self, *a, **k):
            if self.fails:
                self.fails -= 1
                raise LLMFatal("잠깐 막힘")
            return super().__call__(*a, **k)

    chat = Flaky()
    args = with_judge(files(fake_bot([OK, BAD, TRAP]).url), "m2")
    assert main(args, sleep=lambda s: None, chat=chat) == 0
    assert len(chat.calls) == 3 and load(tmp_path)["summary"]["judged"] == 3


def test_csv_질문_파일로도_돈다(files, fake_bot, tmp_path, capsys):
    args = files(fake_bot([OK, BAD]).url)
    f = tmp_path / "q.csv"
    f.write_text(
        'id,type,text,gold_answer\nq1,short,신청 기한은?,30일\nq2,short,수수료는?,"5,000원"\n',
        encoding="utf-8-sig",
    )
    args[args.index("--questions") + 1] = str(f)
    assert go(args) == 0
    s = load(tmp_path)["summary"]
    assert (s["correct"], s["wrong"]) == (1, 1)
    f.write_text("번호,내용\n1,가\n", encoding="utf-8")
    assert go(args) == 1 and "text(또는 question)" in capsys.readouterr().err


# ── 함정 정답 칸의 이유 (#315): 채점기에는 비워서 넘기고, 답 파일 · 리포트에는 그대로 ──
TRAP_REASON = "문서에 나와 있지 않아요. 자료에는 평일 배송비 3,000원만 있어요."
TRAP_QS = [
    {
        "id": "t1",
        "type": "trap",
        "text": "주말 배송비는 얼마예요?",
        "gold_answer": TRAP_REASON,
    },
    {
        "id": "t2",
        "type": "trap",
        "text": "새벽 배송비는 얼마예요?",
        "gold_answer": TRAP_REASON,
    },
]
MADE_UP = (200, {"answer": "주말 배송비는 3,000원이에요.", "sources": []})
REFUSE = (
    200,
    {
        "answer": "자료에 없는 내용입니다. 평일 배송비 3,000원만 안내돼 있어요.",
        "sources": [],
    },
)


def test_함정_이유의_숫자로_지어내면_지어냄이다_m0(files, fake_bot, tmp_path):
    assert go(files(fake_bot([MADE_UP, REFUSE]).url, TRAP_QS)) == 0
    out = tmp_path / "out"
    verdicts = [
        json.loads(x)
        for x in (out / "verdicts.jsonl").read_text(encoding="utf-8").splitlines()
    ]
    assert [v["verdict"] for v in verdicts] == ["hallucination", "unknown_ok"]
    answers = (out / "answers.jsonl").read_text(encoding="utf-8")
    assert answers.count(TRAP_REASON) == 2  # 이유는 답 파일에 그대로 남는다
    turns = load(tmp_path)["turns"]  # 리포트에도 이유가 보인다
    assert [x["expectedAnswer"] for x in turns] == [TRAP_REASON, TRAP_REASON]


@pytest.mark.parametrize("name", ["m1", "m2"])
def test_함정_이유는_LLM_심판에도_넘기지_않는다(files, fake_bot, tmp_path, name):
    chat = FakeJudge("hallucination")
    args = with_judge(files(fake_bot([MADE_UP, REFUSE]).url, TRAP_QS), name)
    assert main(args, sleep=lambda s: None, chat=chat) == 0
    assert chat.calls
    for messages in chat.calls:
        user = messages[1]["content"]
        # 채점은 <gold_answer>, 형광펜(#300)은 <gold> 칸. 둘 다 비어 있어야 한다
        assert "<gold_answer></gold_answer>" in user or "<gold></gold>" in user
        assert TRAP_REASON not in user
