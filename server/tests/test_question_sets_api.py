"""시험지 올리기 · 질문 목록 API. 가짜 DB(풀 · SQL 함수)로 돈다. 파일은 지어낸 작은 시험지."""

import json
from contextlib import contextmanager

import psycopg
import pytest
from fastapi.testclient import TestClient

from server import question_sets_db
from server.db import get_pool
from server.main import app
from server.question_file import BadQuestionFile, parse
from server.routes import question_sets as qs_routes
from server.tests.test_runs_api import FakePool, error_code


def jsonl(*rows) -> bytes:
    return ("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n").encode()


# 1주차 형식: 한 파일에 type · clarifyWith까지
WEEK1 = [
    {
        "id": "T-1",
        "type": "short",
        "kind": "보통",
        "text": "보증금은 얼마예요?",
        "gold_answer": "100원이에요",
        "goldFacts": [{"text": "100원", "required": True}],
        "gold_source": "doc.pdf",
        "gold_pages": [3],
        "sourceChunkId": None,
    },
    {
        "id": "T-2",
        "type": "trap",
        "kind": "함정",
        "text": "해외 병도 돌려받나요?",
        "gold_answer": "",
        "goldFacts": [],
        "gold_source": None,
        "gold_pages": [],
        "sourceChunkId": None,
    },
    {
        "id": "T-3",
        "type": "ambiguous",
        "text": "중도해지하면 이자가 얼마예요?",
        "gold_answer": "연 2%예요",
        "goldFacts": [{"text": "연 2%", "required": True}],
        "sourceChunkId": "doc2-p3-c1",
        "clarifyWith": "청년도약적금이요",
    },
]

# 2주차 형식: 시험지(7칸) + 열쇠
SHEET = [
    {
        "id": "Q-1",
        "text": "입원비는 하루에 얼마까지 나와요?",
        "gold_answer": "아니요, 5만원이에요",
        "goldFacts": [{"text": "5만원", "required": True}],
        "gold_source": "fin.pdf",
        "gold_pages": [4],
        "sourceChunkId": None,
    },
    {
        "id": "Q-2",
        "text": "중도해지하면 이자가 얼마예요?",
        "gold_answer": "청년도약적금은 2%, 일반 적금은 1%예요",
        "goldFacts": [{"text": "2%", "required": True}],
        "gold_source": "fin.pdf",
        "gold_pages": [3, 5],
        "sourceChunkId": None,
    },
    {
        "id": "Q-3",
        "text": "외계인도 가입되나요?",
        "gold_answer": None,
        "goldFacts": [],
        "gold_source": None,
        "gold_pages": [],
        "sourceChunkId": None,
    },
]
CLARIFY = {
    "botShouldAsk": "가입한 상품이 무엇인지",
    "branches": [
        {
            "userReply": "청년도약적금이요",
            "gold_answer": "2%",
            "goldFacts": [{"text": "2%", "required": True}],
            "gold_pages": [3],
        }
    ],
}
KEY = [
    {
        "id": "Q-1",
        "type": "false_premise",
        "kind": "틀린 전제",
        "media": "table",
        "note": "4쪽 표",
        "premise": "10만원이라고 깔고 물음",
    },
    {
        "id": "Q-2",
        "type": "ambiguous",
        "kind": "애매",
        "media": None,
        "clarify": CLARIFY,
    },
    {
        "id": "Q-3",
        "type": "trap",
        "kind": "함정",
        "media": None,
        "trap_answer": {"intendedVerdict": "hallucination", "trick": "지어냄"},
    },
]


class FakeDb:
    def __init__(self):
        self.projects = {1}
        self.names = {(1, "taken")}
        self.chunks = {"doc2-p3-c1"}
        self.inserted = []
        self.sets = {4: [], 5: [self.row()]}
        self.fail_insert = False

    @staticmethod
    def row():
        return {
            "code": "Q-2",
            "type": "ambiguous",
            "text": "중도해지하면?",
            "expected_answer": "2%",
            "gold_facts": [{"text": "2%", "required": True}],
            "gold_source": "fin.pdf",
            "gold_pages": [3],
            "source_chunk_id": None,
            "media": None,
            "clarify_with": None,
            "clarify": CLARIFY,
        }

    def insert(self, conn, project_id, name, split, questions):
        if isinstance(self.fail_insert, BaseException):
            raise self.fail_insert
        if self.fail_insert:
            raise RuntimeError("question_clarify_ambiguous_object 위반 at secret-host")
        self.inserted.append((project_id, name, split, questions))
        return 9

    def install(self, monkeypatch):
        m = monkeypatch.setattr
        m(question_sets_db, "lock_project", lambda c, p: p in self.projects)
        m(question_sets_db, "name_taken", lambda c, p, n: (p, n) in self.names)
        m(
            question_sets_db,
            "missing_chunks",
            lambda c, ids: [i for i in ids if i not in self.chunks],
        )
        m(question_sets_db, "insert_question_set", self.insert)
        m(question_sets_db, "question_set_exists", lambda c, i: i in self.sets)
        m(question_sets_db, "questions", lambda c, i: self.sets[i])


class TxPool(FakePool):
    """연결 블록이 예외로 끝났는지(= psycopg_pool이 되돌림) 적는다."""

    def __init__(self):
        super().__init__()
        self.outcomes = []

    @contextmanager
    def connection(self, timeout=None):
        try:
            yield object()
        except BaseException:
            self.outcomes.append("rollback")
            raise
        self.outcomes.append("commit")


@pytest.fixture
def db(monkeypatch):
    fake = FakeDb()
    fake.install(monkeypatch)
    fake.pool = TxPool()
    app.dependency_overrides[get_pool] = lambda: fake.pool
    yield fake
    app.dependency_overrides.clear()


@pytest.fixture
def client():
    return TestClient(app)


def upload(client, sheet: bytes, key: bytes | None = None, project=1, **form):
    files = {"file": ("sheet.jsonl", sheet, "application/jsonl")}
    if key is not None:
        files["keyFile"] = ("key.jsonl", key, "application/jsonl")
    data = {"name": "finance-1", **form}
    return client.post(f"/api/projects/{project}/question-sets", data=data, files=files)


# ---------- 성공 ----------


def test_week1_one_file(client, db):
    r = upload(client, jsonl(*WEEK1))
    assert r.status_code == 201
    assert r.json() == {
        "questionSetId": 9,
        "name": "finance-1",
        "total": 3,
        "withAnswer": 2,
    }
    project, name, split, qs = db.inserted[0]
    assert (project, name, split) == (1, "finance-1", "tune")
    assert [q.code for q in qs] == ["T-1", "T-2", "T-3"]
    assert qs[0].expected_answer == "100원이에요" and qs[0].gold_pages == [3]
    assert qs[1].type == "trap" and qs[1].expected_answer is None  # "" → NULL
    assert qs[2].clarify_with == "청년도약적금이요" and qs[2].clarify is None
    assert qs[2].source_chunk_id == "doc2-p3-c1"
    assert db.pool.outcomes == ["commit"]


def test_week2_sheet_and_key_merged_by_id(client, db):
    # 열쇠 순서가 달라도 id로 합친다
    r = upload(client, jsonl(*SHEET), jsonl(*reversed(KEY)), split="test")
    assert r.status_code == 201
    assert r.json()["total"] == 3 and r.json()["withAnswer"] == 2
    _, _, split, qs = db.inserted[0]
    assert split == "test"
    q1, q2, q3 = qs
    assert (q1.code, q1.type, q1.media) == ("Q-1", "false_premise", "table")
    assert q2.type == "ambiguous" and q2.clarify == CLARIFY and q2.clarify_with is None
    assert q2.gold_facts == [{"text": "2%", "required": True}]
    assert q3.type == "trap" and q3.expected_answer is None
    # 열쇠의 kind · note · premise · trap_answer는 DB 칸에 없다
    assert not hasattr(q1, "premise") and not hasattr(q3, "trap_answer")


TRAP_REASON = "문서에 나와 있지 않아요. 자료에는 입원비 5만원만 있어요."


def test_week1_trap_reason_saved_but_not_counted(client, db):
    sheet = [
        {**q, "gold_answer": TRAP_REASON} if q["id"] == "T-2" else q for q in WEEK1
    ]
    r = upload(client, jsonl(*sheet))
    assert r.status_code == 201
    assert r.json()["total"] == 3 and r.json()["withAnswer"] == 2
    trap = db.inserted[0][3][1]
    assert trap.type == "trap" and trap.expected_answer == TRAP_REASON


def test_week2_trap_reason_saved_but_not_counted(client, db):
    # 2주차는 type이 열쇠에 있어서, 합친 뒤의 type으로 세야 한다
    sheet = [
        {**q, "gold_answer": TRAP_REASON} if q["id"] == "Q-3" else q for q in SHEET
    ]
    r = upload(client, jsonl(*sheet), jsonl(*KEY))
    assert r.status_code == 201
    assert r.json()["total"] == 3 and r.json()["withAnswer"] == 2
    trap = db.inserted[0][3][2]
    assert trap.type == "trap" and trap.expected_answer == TRAP_REASON


def test_week2_sheet_only_defaults_to_short(client, db):
    r = upload(client, jsonl(SHEET[0]))
    assert r.status_code == 201
    assert db.inserted[0][3][0].type == "short"


def test_name_is_trimmed(client, db):
    r = upload(client, jsonl(WEEK1[0]), name="  finance-2 ")
    assert r.json()["name"] == "finance-2"


# ---------- 400 ----------


@pytest.mark.parametrize(
    "sheet, code, words",
    [
        (
            b'{"id": "a", "text": "x"}\n{"id": "b", "text": \n',
            "invalid_jsonl",
            "2번째 줄",
        ),
        (b"[1, 2]\n", "invalid_jsonl", "1번째 줄"),
        (b"\n\n", "invalid_jsonl", "질문이 없어요"),
        ("﻿".encode() + b'{"id": 1}\n'.replace(b"1}", b'1, "text": "x"}'), None, None),
        (b"\xff\xfe\x00", "invalid_jsonl", "UTF-8"),
        (jsonl({"text": "x"}), "invalid_question", "id가 없어요"),
        (jsonl({"id": "  ", "text": "x"}), "invalid_question", "id가 없어요"),
        (jsonl({"id": "a" * 51, "text": "x"}), "invalid_question", "너무 길어요"),
        (
            jsonl({"id": "a", "text": "x"}, {"id": "a", "text": "y"}),
            "duplicate_question_id",
            "1번째 · 2번째",
        ),
        (jsonl({"id": "a", "type": "yesno", "text": "x"}), "invalid_question", "yesno"),
        (jsonl({"id": "a", "text": ""}), "invalid_question", "text"),
        (
            jsonl({"id": "a", "type": "short", "text": "x", "clarifyWith": "청년"}),
            "invalid_question",
            "ambiguous",
        ),
        (
            jsonl(
                {
                    "id": "a",
                    "type": "short",
                    "text": "x",
                    "clarify": {"botShouldAsk": "?"},
                }
            ),
            "invalid_question",
            "ambiguous",
        ),
        (
            jsonl({"id": "a", "type": "ambiguous", "text": "x", "clarify": ["x"]}),
            "invalid_question",
            "객체",
        ),
        (
            jsonl({"id": "a", "text": "x", "media": "video"}),
            "invalid_question",
            "media",
        ),
        (
            jsonl({"id": "a", "text": "x", "goldFacts": {"text": "y"}}),
            "invalid_question",
            "goldFacts",
        ),
        (
            jsonl({"id": "a", "text": "x", "goldFacts": [{"text": "y"}]}),
            "invalid_question",
            "goldFacts",
        ),
        (
            jsonl(
                {
                    "id": "a",
                    "text": "x",
                    "goldFacts": [{"text": "y", "required": False}],
                }
            ),
            "invalid_question",
            "필수",
        ),
        (
            jsonl({"id": "a", "text": "x", "gold_pages": ["4"]}),
            "invalid_question",
            "gold_pages",
        ),
        (
            jsonl({"id": "a", "text": "x", "gold_source": 3}),
            "invalid_question",
            "gold_source",
        ),
    ],
)
def test_bad_sheet_400(client, db, sheet, code, words):
    r = upload(client, sheet)
    if code is None:  # BOM이 붙은 파일 · 숫자 id는 받는다
        assert r.status_code == 201
        return
    assert r.status_code == 400, r.text
    assert error_code(r) == code
    assert words in r.json()["error"]["message"]
    assert db.inserted == [] and db.pool.outcomes == []  # DB에 가지도 않음


def test_key_ids_mismatch(client, db):
    r = upload(client, jsonl(*SHEET), jsonl(*KEY[:2], {"id": "Q-9", "type": "short"}))
    assert r.status_code == 400
    assert error_code(r) == "question_key_mismatch"
    msg = r.json()["error"]["message"]
    assert "Q-3" in msg and "Q-9" in msg


def test_key_type_disagrees_with_sheet(client, db):
    sheet = [{**SHEET[0], "type": "short"}]
    r = upload(client, jsonl(*sheet), jsonl(KEY[0]))
    assert error_code(r) == "question_key_mismatch"


def test_key_broken_json_names_key_file(client, db):
    r = upload(client, jsonl(*SHEET), b"{oops\n")
    assert error_code(r) == "invalid_jsonl"
    assert "열쇠 1번째 줄" in r.json()["error"]["message"]


def test_key_check_rules_apply_after_merge(client, db):
    # 열쇠가 clarify를 주는데 type이 ambiguous가 아니면 막는다 (DB CHECK)
    key = [{**KEY[0], "clarify": CLARIFY}, KEY[1], KEY[2]]
    r = upload(client, jsonl(*SHEET), jsonl(*key))
    assert error_code(r) == "invalid_question"


def test_file_too_large(client, db, monkeypatch):
    monkeypatch.setattr(qs_routes, "MAX_FILE_BYTES", 100)
    r = upload(client, jsonl(*WEEK1))
    assert r.status_code == 400 and error_code(r) == "file_too_large"


def test_key_file_too_large(client, db, monkeypatch):
    monkeypatch.setattr(qs_routes, "MAX_FILE_BYTES", 400)
    r = upload(client, jsonl(SHEET[0]), jsonl(*KEY) * 3)
    assert error_code(r) == "file_too_large" and "열쇠" in r.json()["error"]["message"]


@pytest.mark.parametrize("form", [{"split": "seal"}, {"name": ""}, {"name": "x" * 101}])
def test_bad_form_fields(client, db, form):
    r = upload(client, jsonl(WEEK1[0]), **form)
    assert r.status_code == 400 and error_code(r) == "invalid_request"


def test_missing_file_is_invalid_request(client, db):
    r = client.post("/api/projects/1/question-sets", data={"name": "a"})
    assert r.status_code == 400 and error_code(r) == "invalid_request"


def test_unknown_source_chunk(client, db):
    rows = [{**WEEK1[0], "sourceChunkId": "nope-p1-c1"}]
    r = upload(client, jsonl(*rows))
    assert r.status_code == 400 and error_code(r) == "source_chunk_not_found"
    assert "nope-p1-c1" in r.json()["error"]["message"]
    assert db.inserted == []


# ---------- 404 · 409 · 503 · 되돌림 ----------


def test_unknown_project_404(client, db):
    r = upload(client, jsonl(*WEEK1), project=77)
    assert r.status_code == 404 and error_code(r) == "project_not_found"
    assert db.inserted == []


def test_same_name_409(client, db):
    r = upload(client, jsonl(*WEEK1), name="taken")
    assert r.status_code == 409 and error_code(r) == "question_set_name_taken"
    assert db.inserted == []


def test_insert_failure_rolls_back_and_hides_detail(client, db):
    db.fail_insert = True
    r = upload(client, jsonl(*WEEK1))
    assert r.status_code == 503 and error_code(r) == "db_unavailable"
    assert "secret-host" not in r.text
    # 연결 블록이 예외로 끝남 = psycopg_pool이 트랜잭션을 되돌림 (시험지 줄도 안 남음)
    assert db.pool.outcomes == ["rollback"]


def test_db_down_503(client, db):
    app.dependency_overrides[get_pool] = lambda: FakePool(fail=True)
    r = upload(client, jsonl(*WEEK1))
    assert r.status_code == 503 and "secret-host" not in r.text


# ---------- 질문 목록 ----------


def test_list_questions(client, db):
    r = client.get("/api/question-sets/5/questions")
    assert r.status_code == 200
    assert r.json() == [
        {
            "questionId": "Q-2",
            "type": "ambiguous",
            "text": "중도해지하면?",
            "expectedAnswer": "2%",
            "goldFacts": [{"text": "2%", "required": True}],
            "goldSource": "fin.pdf",
            "goldPages": [3],
            "sourceChunkId": None,
            "media": None,
            "clarifyWith": None,
            "clarify": CLARIFY,
        }
    ]


def test_list_questions_empty_and_404(client, db):
    assert client.get("/api/question-sets/4/questions").json() == []
    r = client.get("/api/question-sets/99/questions")
    assert r.status_code == 404 and error_code(r) == "question_set_not_found"


# ---------- 파서 단독 ----------


def test_parse_keeps_sheet_order_and_ignores_extra_fields():
    qs = parse(jsonl(*SHEET), jsonl(*KEY))
    assert [q.code for q in qs] == ["Q-1", "Q-2", "Q-3"]


def test_parse_blank_lines_skipped():
    qs = parse(jsonl(WEEK1[0]) + b"\n\n" + jsonl(WEEK1[1]))
    assert len(qs) == 2


def test_parse_error_carries_line_and_id():
    with pytest.raises(BadQuestionFile) as e:
        parse(jsonl(WEEK1[0], {"id": "T-9", "type": "x", "text": "y"}))
    assert "2번째 줄(id T-9)" in e.value.message


# ---------- #260 리뷰 nit ----------


def test_unicode_line_separators_inside_text_are_kept():
    # splitlines()였다면 U+2028 · U+0085에서 줄이 잘려 JSON이 깨졌다
    text = "첫 줄\u2028둘째 줄\x85셋째 줄"
    raw = json.dumps({"id": "a", "text": text}, ensure_ascii=False).encode()
    qs = parse(raw + b"\r\n" + jsonl(WEEK1[0]))  # CRLF 줄바꿈도 받는다
    assert [q.code for q in qs] == ["a", "T-1"]
    assert qs[0].text == text


def test_upload_with_unicode_line_separators(client, db):
    row = {**WEEK1[0], "text": "보증금은\u2028얼마\x85예요?"}
    r = upload(client, jsonl(row))
    assert r.status_code == 201
    assert db.inserted[0][3][0].text == "보증금은\u2028얼마\x85예요?"


class _Diag:
    def __init__(self, column=None, constraint=None):
        self.column_name = column
        self.constraint_name = constraint


def _db_error(cls, column=None, constraint=None):
    class E(cls):
        diag = _Diag(column, constraint)

    return E("new row violates check constraint at secret-host")


@pytest.mark.parametrize(
    "exc, where",
    [
        (
            _db_error(psycopg.errors.CheckViolation, constraint="question_type_check"),
            "question_type_check",
        ),
        (_db_error(psycopg.errors.NotNullViolation, column="text"), "text"),
        (
            _db_error(
                psycopg.errors.ForeignKeyViolation,
                constraint="question_source_chunk_id_fkey",
            ),
            "question_source_chunk_id_fkey",
        ),
        (_db_error(psycopg.errors.StringDataRightTruncation), None),
    ],
)
def test_db_rejects_row_is_400(client, db, exc, where):
    db.fail_insert = exc
    r = upload(client, jsonl(*WEEK1))
    assert r.status_code == 400 and error_code(r) == "invalid_question"
    msg = r.json()["error"]["message"]
    if where:
        assert where in msg
    assert "secret-host" not in r.text
    assert db.pool.outcomes == ["rollback"]  # 그래도 통째로 되돌린다


def test_connection_error_stays_503(client, db):
    db.fail_insert = psycopg.OperationalError(
        "server closed the connection at secret-host"
    )
    r = upload(client, jsonl(*WEEK1))
    assert r.status_code == 503 and error_code(r) == "db_unavailable"
    assert "secret-host" not in r.text


def _ambiguous(clarify):
    return jsonl(
        {
            "id": "a",
            "type": "ambiguous",
            "text": "이자는?",
            "gold_answer": "2%",
            "clarify": clarify,
        }
    )


BRANCH = CLARIFY["branches"][0]


@pytest.mark.parametrize(
    "clarify, words",
    [
        ({"branches": [BRANCH]}, "botShouldAsk"),
        ({"botShouldAsk": True, "branches": [BRANCH]}, "botShouldAsk"),
        ({"botShouldAsk": "  ", "branches": [BRANCH]}, "botShouldAsk"),
        ({"botShouldAsk": "상품"}, "branches"),
        ({"botShouldAsk": "상품", "branches": []}, "branches"),
        ({"botShouldAsk": "상품", "branches": {"userReply": "x"}}, "branches"),
        ({"botShouldAsk": "상품", "branches": ["청년"]}, "1번째"),
        (
            {"botShouldAsk": "상품", "branches": [BRANCH, {**BRANCH, "userReply": ""}]},
            "2번째의 userReply",
        ),
        ({"botShouldAsk": "상품", "branches": [{"userReply": "청년"}]}, "gold_answer"),
        (
            {
                "botShouldAsk": "상품",
                "branches": [{**BRANCH, "goldFacts": [{"text": "x"}]}],
            },
            "goldFacts",
        ),
        (
            {"botShouldAsk": "상품", "branches": [{**BRANCH, "gold_pages": "3"}]},
            "gold_pages",
        ),
    ],
)
def test_bad_clarify_shape_400(client, db, clarify, words):
    r = upload(client, _ambiguous(clarify))
    assert r.status_code == 400 and error_code(r) == "invalid_question", r.text
    assert words in r.json()["error"]["message"]
    assert db.inserted == []


def test_clarify_branch_without_optional_fields_ok(client, db):
    # goldFacts · gold_pages는 data-format 예시에 있지만 빠져도 받는다 (가볍게만 본다)
    r = upload(
        client,
        _ambiguous(
            {
                "botShouldAsk": "상품",
                "branches": [{"userReply": "청년", "gold_answer": "2%"}],
            }
        ),
    )
    assert r.status_code == 201
