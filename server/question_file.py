"""시험지 파일(JSONL) 읽기 · 검사. DB 없이 돈다 (docs/data-format.md "질문" · "시험지 · 열쇠 · 지어낸 답").

- 1주차: 파일 하나 (id · type · text · gold_answer · goldFacts · gold_source · gold_pages · sourceChunkId · clarifyWith)
- 2주차: 시험지(_튜닝40) + 열쇠(_열쇠40)를 id로 합친다. 열쇠에서는 type · media · clarify만 쓴다.
  kind · note · premise · trap_answer는 버린다 (DB 저장 009).

DB CHECK에 걸릴 것은 여기서 먼저 막는다. 틀리면 BadQuestionFile(code, message)을 던진다.
code는 api.md 에러 표 방식 (화면이 code로 나눔). message에는 몇 번째 줄 · 어느 id인지 적는다.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field

TYPES = ("short", "condition", "trap", "ambiguous", "false_premise")
MEDIA = ("table", "image")
DEFAULT_TYPE = "short"  # DB 기본값과 같음. 열쇠 없는 2주차 시험지 · type 없는 줄

# DB 칸 길이 (001_create_tables.sql)
MAX_CODE = 50
MAX_GOLD_SOURCE = 500
MAX_CHUNK_ID = 100


class BadQuestionFile(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass
class Question:
    """marker.question 한 줄 (DB 칸 이름)."""

    code: str
    text: str
    type: str = DEFAULT_TYPE
    expected_answer: str | None = None
    gold_facts: list | None = None
    gold_source: str | None = None
    gold_pages: list[int] | None = None
    source_chunk_id: str | None = None
    media: str | None = None
    clarify_with: str | None = None
    clarify: dict | None = field(default=None)

    @property
    def has_answer(self) -> bool:
        """채점에 쓸 정답이 있나. 함정(trap)의 정답 칸 글은 이유 설명이라 세지 않는다 (#279)."""
        return self.type != "trap" and self.expected_answer is not None


def read_jsonl(data: bytes, label: str) -> list[tuple[int, dict]]:
    """(줄 번호, 객체) 목록. 빈 줄은 건너뛴다. label은 에러에 쓰는 파일 이름 (시험지 · 열쇠)."""
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise BadQuestionFile("invalid_jsonl", f"{label} 파일이 UTF-8이 아니에요")
    rows = []
    # splitlines()는 U+2028 · U+0085 같은 글자에서도 줄을 잘라서, JSONL 줄바꿈으로만 나눈다
    for no, line in enumerate(text.split("\n"), start=1):
        line = line.removesuffix("\r")
        if not line.strip():
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError:
            raise BadQuestionFile(
                "invalid_jsonl", f"{label} {no}번째 줄이 JSON이 아니에요"
            )
        if not isinstance(obj, dict):
            raise BadQuestionFile(
                "invalid_jsonl", f"{label} {no}번째 줄이 객체({{...}})가 아니에요"
            )
        rows.append((no, obj))
    if not rows:
        raise BadQuestionFile("invalid_jsonl", f"{label} 파일에 질문이 없어요")
    return rows


def _id_of(no: int, obj: dict, label: str) -> str:
    raw = obj.get("id")
    # bool은 int의 하위형이라 먼저 뺀다
    if isinstance(raw, bool) or not isinstance(raw, (str, int)):
        raise BadQuestionFile("invalid_question", f"{label} {no}번째 줄에 id가 없어요")
    code = str(raw).strip()
    if not code:
        raise BadQuestionFile("invalid_question", f"{label} {no}번째 줄에 id가 없어요")
    if len(code) > MAX_CODE:
        raise BadQuestionFile(
            "invalid_question",
            f"{label} {no}번째 줄 id가 너무 길어요 ({MAX_CODE}자까지)",
        )
    return code


def _index(rows: list[tuple[int, dict]], label: str) -> dict[str, tuple[int, dict]]:
    out: dict[str, tuple[int, dict]] = {}
    for no, obj in rows:
        code = _id_of(no, obj, label)
        if code in out:
            raise BadQuestionFile(
                "duplicate_question_id",
                f"{label}에 id {code}가 두 번 있어요 ({out[code][0]}번째 · {no}번째 줄)",
            )
        out[code] = (no, obj)
    return out


def _opt_str(obj: dict, key: str, where: str, max_len: int | None = None):
    v = obj.get(key)
    if v is None:
        return None
    if not isinstance(v, str):
        raise BadQuestionFile("invalid_question", f"{where}: {key}는 글자여야 해요")
    v = v.strip()
    if max_len is not None and len(v) > max_len:
        raise BadQuestionFile(
            "invalid_question", f"{where}: {key}가 너무 길어요 ({max_len}자까지)"
        )
    return v or None


def _gold_facts(v, where: str) -> list | None:
    if v is None:
        return None
    if not isinstance(v, list):
        raise BadQuestionFile(
            "invalid_question", f"{where}: goldFacts는 목록이어야 해요"
        )
    for f in v:
        if (
            not isinstance(f, dict)
            or not isinstance(f.get("text"), str)
            or not f["text"].strip()
            or not isinstance(f.get("required"), bool)
        ):
            raise BadQuestionFile(
                "invalid_question",
                f'{where}: goldFacts 한 칸은 {{"text": 글자, "required": true/false}}예요',
            )
    if v and not any(f["required"] for f in v):
        raise BadQuestionFile(
            "invalid_question",
            f"{where}: goldFacts에 필수(required: true)가 하나도 없어요",
        )
    return v


def _pages(v, where: str) -> list[int] | None:
    if v is None:
        return None
    if not isinstance(v, list) or any(
        isinstance(p, bool) or not isinstance(p, int) for p in v
    ):
        raise BadQuestionFile(
            "invalid_question", f"{where}: gold_pages는 쪽 번호(숫자) 목록이어야 해요"
        )
    return v


def _check_clarify(clarify: dict, where: str) -> None:
    """열쇠 clarify 모양만 가볍게 본다 (data-format "시험지 · 열쇠 · 지어낸 답"):
    {"botShouldAsk": 글자, "branches": [{"userReply", "gold_answer", "goldFacts", "gold_pages"}, ...]}"""
    ask = clarify.get("botShouldAsk")
    if not isinstance(ask, str) or not ask.strip():
        raise BadQuestionFile(
            "invalid_question",
            f"{where}: clarify.botShouldAsk(되물어야 할 것)가 비어 있어요",
        )
    branches = clarify.get("branches")
    if not isinstance(branches, list) or not branches:
        raise BadQuestionFile(
            "invalid_question",
            f"{where}: clarify.branches는 가지가 하나 이상인 목록이에요",
        )
    for i, b in enumerate(branches, start=1):
        at = f"{where}: clarify.branches {i}번째"
        if not isinstance(b, dict):
            raise BadQuestionFile("invalid_question", f"{at}가 객체가 아니에요")
        for k in ("userReply", "gold_answer"):
            if not isinstance(b.get(k), str) or not b[k].strip():
                raise BadQuestionFile("invalid_question", f"{at}의 {k}가 비어 있어요")
        _gold_facts(b.get("goldFacts"), at)
        _pages(b.get("gold_pages"), at)


def to_question(code: str, obj: dict, where: str) -> Question:
    """합친 한 줄(시험지 칸 + 열쇠 칸)을 DB 한 줄로 바꾸며 검사한다."""
    qtype = obj.get("type")
    if qtype is None:
        qtype = DEFAULT_TYPE
    if qtype not in TYPES:
        raise BadQuestionFile(
            "invalid_question",
            f"{where}: type은 {' · '.join(TYPES)} 중 하나예요 (받은 값: {qtype})",
        )
    text = _opt_str(obj, "text", where)
    if text is None:
        raise BadQuestionFile("invalid_question", f"{where}: text(질문)가 비어 있어요")

    answer = _opt_str(obj, "gold_answer", where)
    # 정답 칸은 비어 있어도 막지 않는다: 정답 없이 문서로만 채점하는 시험지도 있다
    # (api.md withAnswer · nothing_to_judge). 함정(trap)은 비우거나 "문서에 나와 있지 않아요"와 이유를
    # 적는데(#279), 이유는 사람이 읽는 설명이라 그대로 저장만 한다. 함정인지는 type으로 안다.

    clarify_with = _opt_str(obj, "clarifyWith", where)
    clarify = obj.get("clarify")
    if clarify is not None and not isinstance(clarify, dict):
        raise BadQuestionFile("invalid_question", f"{where}: clarify는 객체여야 해요")
    if (clarify_with is not None or clarify is not None) and qtype != "ambiguous":
        raise BadQuestionFile(
            "invalid_question",
            f"{where}: clarifyWith · clarify는 애매한(ambiguous) 질문에만 넣어요",
        )
    if clarify is not None:
        _check_clarify(clarify, where)

    media = obj.get("media")
    if media is not None and media not in MEDIA:
        raise BadQuestionFile(
            "invalid_question", f"{where}: media는 table · image 또는 null이에요"
        )

    return Question(
        code=code,
        text=text,
        type=qtype,
        expected_answer=answer,
        gold_facts=_gold_facts(obj.get("goldFacts"), where),
        gold_source=_opt_str(obj, "gold_source", where, MAX_GOLD_SOURCE),
        gold_pages=_pages(obj.get("gold_pages"), where),
        source_chunk_id=_opt_str(obj, "sourceChunkId", where, MAX_CHUNK_ID),
        media=media,
        clarify_with=clarify_with,
        clarify=clarify,
    )


# 열쇠에서 가져오는 칸. 나머지(kind · note · premise · trap_answer)는 DB에 넣지 않는다.
KEY_FIELDS = ("type", "media", "clarify")


def parse(sheet: bytes, key: bytes | None = None) -> list[Question]:
    """시험지(1주차 파일 또는 2주차 시험지) + 열쇠(선택)를 읽어 질문 목록으로. 순서는 시험지 순서."""
    label = "시험지" if key is not None else "파일"
    sheet_rows = _index(read_jsonl(sheet, label), label)
    keys: dict[str, tuple[int, dict]] = {}
    if key is not None:
        keys = _index(read_jsonl(key, "열쇠"), "열쇠")
        only_sheet = [c for c in sheet_rows if c not in keys]
        only_key = [c for c in keys if c not in sheet_rows]
        if only_sheet or only_key:
            parts = []
            if only_sheet:
                parts.append("열쇠에 없는 id: " + ", ".join(only_sheet[:5]))
            if only_key:
                parts.append("시험지에 없는 id: " + ", ".join(only_key[:5]))
            raise BadQuestionFile(
                "question_key_mismatch",
                "시험지와 열쇠의 id가 안 맞아요 (" + " / ".join(parts) + ")",
            )

    out = []
    for code, (no, obj) in sheet_rows.items():
        merged = dict(obj)
        if code in keys:
            key_obj = keys[code][1]
            if "type" in obj and "type" in key_obj and obj["type"] != key_obj["type"]:
                raise BadQuestionFile(
                    "question_key_mismatch",
                    f"id {code}: 시험지와 열쇠의 type이 달라요",
                )
            for f in KEY_FIELDS:
                if f in key_obj:
                    merged[f] = key_obj[f]
        out.append(to_question(code, merged, f"{label} {no}번째 줄(id {code})"))
    return out
