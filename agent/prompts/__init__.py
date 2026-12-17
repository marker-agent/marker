"""MARKER 프롬프트 레지스트리 (#197, 12/17 팀 결정 B).

프롬프트는 코드 상수가 아니라 이 폴더의 `이름.버전.txt`에 둔다. 코드는 쓰는 버전을 정해서 읽기만 한다.
- `registry.json`: 버전마다 어디서 쓰나 · 상태 · 날짜 · 이전 판 · 바뀐 점 · 왜 · 결과
- 옛 버전 · `-exp`(실험만 하고 안 쓴 판)도 지우지 않는다. 바꿀 땐 새 파일을 더하고 코드의 버전 번호만 올린다
- 파일 끝 줄바꿈 하나는 읽을 때 뗀다 (편집기가 붙여도 프롬프트 글자는 그대로)

    from prompts import load
    SYSTEM = load("judge.system", "v1.3")
"""

from __future__ import annotations

import json
from pathlib import Path

DIR = Path(__file__).resolve().parent
DEFAULT_KEY = "(그 밖)"  # 안내 목록 파일에서 '나머지 경우'를 뜻하는 줄 이름


def path(name: str, version: str) -> Path:
    return DIR / f"{name}.{version}.txt"


def load(name: str, version: str) -> str:
    """프롬프트 글 하나. 없으면 FileNotFoundError (버전 번호 오타를 바로 알게)."""
    text = path(name, version).read_text(encoding="utf-8")
    return text[:-1] if text.endswith("\n") else text


def load_notes(name: str, version: str) -> tuple[dict[str, str], str]:
    """'키: 글' 줄로 된 안내 목록 → ({키: 글}, 나머지 경우 글). 예: judge.type-note."""
    notes, default = {}, ""
    for line in load(name, version).splitlines():
        key, _, text = line.partition(": ")
        if key == DEFAULT_KEY:
            default = text
        else:
            notes[key] = text
    return notes, default


def registry() -> list[dict]:
    return json.loads((DIR / "registry.json").read_text(encoding="utf-8"))
