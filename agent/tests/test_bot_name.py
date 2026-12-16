"""같은 버전(v1-finance)의 봇 여러 개를 봇 이름(botName)으로 나누는지 (#68).

버전 이름이 v번호-장르(#65)가 되면서 같은 장르의 v1 봇 4개가 모두 같은 version이 된다.
예전 답 파일(봇 이름 없음)은 지금처럼 (id, version)으로 동작해야 한다.
"""

import json

from connect.run_ask import load_jsonl, run
from judge.rule import judge
from judge.run_m0 import load_answers, load_labels, summarize

SRC = "행정안내.pdf"
QUESTIONS = [
    {
        "id": "q1",
        "text": "수수료는 얼마인가요?",
        "gold_answer": "수수료는 5,000원이다.",
        "gold_source": SRC,
        "gold_pages": [7],
    },
    {
        "id": "q2",
        "text": "신청 기간은?",
        "gold_answer": "3월 1일부터 15일까지이다.",
        "gold_source": SRC,
        "gold_pages": [8],
    },
]
OK = (
    200,
    {
        "answer": "5,000원입니다.",
        "sources": [{"source": SRC, "page": 7, "chunk_id": "d1-p7-c1"}],
    },
)


def bot(name, url):
    return {"name": name, "version": "v1-finance", "url": url, "timeout_sec": 5}


def write_jsonl(path, rows):
    path.write_text(
        "\n".join(json.dumps(r, ensure_ascii=False) for r in rows), encoding="utf-8"
    )


# ── run_ask: 이어 하기는 봇마다 따로 ─────────────────────────────


def test_second_bot_with_same_version_is_not_skipped(fake_bot, tmp_path):
    """같은 답 파일에 같은 버전 봇 2개: 두 번째 봇도 질문을 전부 묻는다."""
    out = tmp_path / "answers.jsonl"
    a, b = fake_bot([OK]), fake_bot([OK])

    run(bot("alvin777-max", a.url), QUESTIONS, out, sleep=lambda s: None)
    summary = run(bot("NateYu710", b.url), QUESTIONS, out, sleep=lambda s: None)

    assert summary["skipped"] == 0 and summary["ok"] == 2
    assert len(b.requests) == 2
    assert [(r["botName"], r["questionId"]) for r in load_jsonl(out)] == [
        ("alvin777-max", "q1"),
        ("alvin777-max", "q2"),
        ("NateYu710", "q1"),
        ("NateYu710", "q2"),
    ]


def test_resume_is_per_bot(fake_bot, tmp_path):
    """같은 봇을 다시 돌리면 그 봇이 이미 답한 질문만 건너뛴다."""
    out = tmp_path / "answers.jsonl"
    a = fake_bot([OK])
    run(bot("alvin777-max", a.url), QUESTIONS, out, sleep=lambda s: None)

    again = run(bot("alvin777-max", a.url), QUESTIONS, out, sleep=lambda s: None)

    assert again["skipped"] == 2 and again["ok"] == 0


# ── m0: 봇 여러 개 답을 합쳐도 다 남는다 ───────────────────────────


def test_load_answers_keeps_each_bot(tmp_path):
    path = tmp_path / "answers.jsonl"
    write_jsonl(
        path,
        [
            {
                "id": "q1",
                "version": "v1-finance",
                "botName": "alvin777-max",
                "answer": "5,000원",
            },
            {
                "id": "q1",
                "version": "v1-finance",
                "botName": "NateYu710",
                "answer": "3,000원",
            },
        ],
    )

    assert sorted(r["botName"] for r in load_answers(path)) == [
        "NateYu710",
        "alvin777-max",
    ]


def test_load_answers_old_file_without_bot_name(tmp_path):
    """봇 이름이 없는 예전 파일: (id, version)마다 성공한 답 하나 (실패 줄이 뒤에 와도 성공을 남김)."""
    path = tmp_path / "answers.jsonl"
    write_jsonl(
        path,
        [
            {"id": "q1", "version": "v1", "answer": "5,000원"},
            {"id": "q1", "version": "v1", "answer": None, "error": "503"},
        ],
    )

    rows = load_answers(path)

    assert len(rows) == 1 and rows[0]["answer"] == "5,000원"


def test_judge_carries_bot_name():
    r = judge(
        {
            "id": "q1",
            "version": "v1-finance",
            "botName": "alvin777-max",
            "answer": "5,000원입니다.",
            "gold_answer": "수수료는 5,000원이다.",
            "gold_source": SRC,
            "gold_pages": [7],
            "sources": [],
        }
    )

    assert r["botName"] == "alvin777-max" and r["botVersion"] == "v1-finance"


def test_summary_and_labels_split_by_bot(tmp_path):
    """요약은 '봇 이름 · 버전'마다, 사람 라벨도 봇 이름까지 맞춰 짝짓는다."""
    results = [
        judge(
            {
                "id": "a",
                "version": "v1-finance",
                "botName": "alvin777-max",
                "answer": "5,000원입니다.",
                "gold_answer": "수수료는 5,000원이다.",
                "gold_source": SRC,
                "gold_pages": [7],
                "sources": [],
            }
        ),
        judge(
            {
                "id": "a",
                "version": "v1-finance",
                "botName": "NateYu710",
                "answer": "3,000원입니다.",
                "gold_answer": "수수료는 5,000원이다.",
                "gold_source": SRC,
                "gold_pages": [7],
                "sources": [],
            }
        ),
    ]
    labels_csv = tmp_path / "labels.csv"
    labels_csv.write_text(
        "id,bot,version,label\na,alvin777-max,v1-finance,정답\na,NateYu710,v1-finance,오답\n",
        encoding="utf-8",
    )

    s = summarize(results, load_labels(labels_csv))

    assert (
        s["alvin777-max · v1-finance"]["n"] == 1
        and s["NateYu710 · v1-finance"]["n"] == 1
    )
    assert s["labels"]["n"] == 2 and s["labels"]["agreement"] == 1.0


def test_load_labels_without_bot_column_still_works(tmp_path):
    labels_csv = tmp_path / "labels.csv"
    labels_csv.write_text("id,version,label\na,v1,정답\n", encoding="utf-8")

    assert load_labels(labels_csv) == {("a", "v1"): "정답"}


# ── #69 리뷰: 라벨에 bot 칸이 없을 때 ─────────────────────────────


def _graded(bot, answer="5,000원입니다."):
    return judge(
        {
            "id": "a",
            "version": "v1-finance",
            "botName": bot,
            "answer": answer,
            "gold_answer": "수수료는 5,000원이다.",
            "gold_source": SRC,
            "gold_pages": [7],
            "sources": [],
        }
    )


def test_labels_without_bot_column_pair_by_question_and_version():
    """답에는 botName이 늘 붙지만 라벨은 (질문, 버전)뿐일 때: 봇이 하나면 (질문, 버전)으로 짝짓는다.
    v2부터는 장르마다 봇 하나라 bot 칸 없는 라벨이 기본이 된다."""
    s = summarize([_graded("alvin777-max")], {("a", "v1-finance"): "정답"})

    assert s["labels"]["n"] == 1 and s["labels"]["agreement"] == 1.0


def test_labels_without_bot_column_but_many_bots_is_an_error():
    """같은 버전 봇이 여럿인데 라벨에 bot 칸이 없으면 어느 봇 라벨인지 몰라서 에러 (말없이 0개로 두지 않는다)."""
    import pytest

    with pytest.raises(ValueError, match="bot"):
        summarize(
            [_graded("alvin777-max"), _graded("woong3e")], {("a", "v1-finance"): "정답"}
        )
