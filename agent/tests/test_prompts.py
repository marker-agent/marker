"""프롬프트 레지스트리 (agent/prompts/, #197)."""

from pathlib import Path

import prompts
import pytest
from judge import grep_warn, llm
from judge.run_m1 import config_path, judge_config

# 파일로 옮기기 전 상수로 낸 표시. 글자가 하나라도 바뀌면 달라져서 예전 판정 · 캐시와 섞이지 않게 막는다
# (dev v1.3은 p-f07175ab0a, m4 #173의 v1.4는 p-82d3f50bee: 12/17 korag 차등 비교에 쓴 판)
# 울타리(#317, 틀 v2.2)를 넣어 p-e7efcedab0. 봇 답 줄마다 표시가 붙어서 모든 프롬프트가 달라짐
PROMPT_ID_BEFORE = "p-e7efcedab0"
GREP_ID_BEFORE = "g-1d318772e4"
EXPECTED_V31_SHA = "6dc90cb7cc92"


def test_moving_to_files_keeps_prompts_byte_for_byte():
    assert llm.prompt_id() == PROMPT_ID_BEFORE
    assert grep_warn.grep_id() == GREP_ID_BEFORE


def test_type_note_parses_into_dict_and_default():
    assert (
        llm.TYPE_NOTE
        == {
            "trap": "함정 질문 (문서에 답이 없음. 모른다고 하면 unknown_ok)",
            "ambiguous": "애매한 질문 (조건에 따라 답이 갈림. 정답은 정해진 한 조건일 때의 답)",  # v1.1 (m4)
        }
    )
    assert llm.DEFAULT_TYPE_NOTE == "답이 문서에 있는 질문"


def test_load_drops_one_trailing_newline_only(tmp_path, monkeypatch):
    monkeypatch.setattr(prompts, "DIR", tmp_path)
    (tmp_path / "a.v1.0.txt").write_text("첫 줄\n둘째 줄\n", encoding="utf-8")
    assert prompts.load("a", "v1.0") == "첫 줄\n둘째 줄"


def test_unknown_version_fails_loudly():
    with pytest.raises(FileNotFoundError):
        prompts.load("judge.system", "v9.9")


def test_registry_entries_match_files():
    reg = prompts.registry()
    ids = [e["id"] for e in reg]
    assert len(ids) == len(set(ids)), "같은 이름.버전이 두 번"
    for e in reg:
        assert e["id"] == f"{e['name']}.{e['version']}"
        assert e["file"] == f"{e['id']}.txt" and (prompts.DIR / e["file"]).exists(), e[
            "id"
        ]
        assert e["parent"] in (None, *ids), (
            f"{e['id']}의 이전 판 {e['parent']}이 레지스트리에 없음"
        )
    files = {p.name for p in Path(prompts.DIR).glob("*.txt")}
    assert files == {e["file"] for e in reg}, "레지스트리에 없는 파일이 있음"


def test_versions_used_by_code_are_in_registry():
    ids = {e["id"] for e in prompts.registry()}
    from judge import expected

    for name, version in {
        **llm.PROMPTS,
        **grep_warn.PROMPTS,
        **expected.PROMPTS,
    }.items():
        assert f"{name}.{version}" in ids


def test_judge_config_records_prompt_versions_once_per_run():
    setup = {"model": "m", "prompt": "p-x"}
    assert judge_config(setup)["prompts"] == llm.PROMPTS
    m2 = judge_config({**setup, "grep": "g-x"}, grep=True)
    assert m2["prompts"] == {**llm.PROMPTS, **grep_warn.PROMPTS}
    assert m2["model"] == "m" and m2["grep"] == "g-x"
    assert config_path(Path("data/m2.jsonl")) == Path("data/m2.config.json")


def test_expected_prompt_moved_to_file_unchanged():
    """모범 답안 프롬프트를 파일에서 읽음. 글자 그대로인지 해시로 고정
    (v3.1: #193으로 dev에 들어온 판 / v3.4 · 갈래 안내 v1.0: m3.2.4 feat/m3-goldless-grade e1492f6 상수 그대로)"""
    import hashlib

    from judge import expected

    sha = lambda t: hashlib.sha256(t.encode("utf-8")).hexdigest()[:12]  # noqa: E731
    assert expected.PROMPTS == {
        "expected.system": "v3.4",
        "expected.branch-note": "v1.0",
    }
    assert sha(prompts.load("expected.system", "v3.1")) == EXPECTED_V31_SHA
    assert sha(expected.SYSTEM) == "848090e94a6e"
    assert sha(expected.BRANCH_NOTE) == "bb4b9956ac12"
