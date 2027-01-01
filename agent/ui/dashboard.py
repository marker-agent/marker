"""개발자 화면: 채점 결과 파일을 읽어 채점기 숫자를 보여 준다 (#213, docs/judging.md "③ 개발자 화면").

서버 · DB 없이 돈다. MARKER가 낸 파일만 읽는다.
- 판정 파일 (`run_m1` 결과 jsonl, docs/data-format.md 판정 모양). 여러 개 주면 첫 파일이 지금 실행, 나머지는 "Runs" 표에
- 답 파일 (`--answers`, 질문 · 봇 답 · 정답 · 봇이 본 조각)
- 사람 라벨 CSV (`--labels`, 선택). 있을 때만 혼동행렬 · 재현율 · 정밀도 카드가 나온다

지키는 것
- 키 값은 화면 데이터에 넣지 않는다. 키는 "있음 / 없음"만, 채점 설정은 정해 둔 칸(모델 · effort · 프롬프트 표시)만 옮긴다
- 부분은 재현율 · 정밀도에서 틀림 쪽 (judge.run_m0의 같은 표를 씀)
- 창은 127.0.0.1에서만 연다

    uv run --extra ui python -m ui.dashboard m2_run1.jsonl m2_run2.jsonl --answers answers_80.jsonl --labels labels_80.csv
    uv run python -m ui.dashboard m2_run1.jsonl --answers answers_80.jsonl --out dash.html   # 창 없이 파일만
"""

from __future__ import annotations

import argparse
import ast
import base64
import contextlib
import csv
import filecmp
import hashlib
import io
import json
import os
import posixpath
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unicodedata
import webbrowser
import zipfile
from collections import Counter
from datetime import datetime, timedelta
from functools import partial
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit
from xml.etree import ElementTree

from judge.run_m0 import (
    VERDICT_TO_BINARY,
    answer_key,
    load_labels,
    pair_labels,
    recall_precision,
)
from pipeline.report import JUDGE_NAMES, answer_parts, gold_parts, legend, mark_words

from ui import winframe

# 화면 틀: 디자인 시안(개발자 화면 ko.html, 12/17)을 실제 결과용으로 고친 것. 지금은 검사 목록 · 결과만 연결
TEMPLATE = Path(__file__).with_name("app.html")
# 새 개발자 시안(12/31) 화면 (#389). 아직 안 옮긴 화면은 /old(app.html)에서 연다
WORK = Path(__file__).with_name("work.html")
GUIDE = Path(__file__).with_name("guide.html")  # 사용법 팝업 그림
ICON = Path(__file__).with_name("marker.ico")  # 창 제목줄 그림과 같은 형광펜 (12/23)
PLACEHOLDER = "/*__MARKER_DATA__*/null"
# 화면에 옮기는 채점 설정 칸. base_url처럼 주소 · 키가 들어갈 수 있는 칸은 일부러 뺀다
SETUP_KEYS = ("model", "reasoning_effort", "temperature", "prompt", "grep")
KEY_ENV = ("OPENAI_API_KEY", "JEV_API_KEY")
FLOOR = {
    "recall": 0.95,
    "precision": 0.70,
}  # evaluation.md "MARKER 채점기 지표" 바닥선


def read_jsonl(path: Path) -> list[dict]:
    with open(path, encoding="utf-8") as fp:
        return [json.loads(line) for line in fp if line.strip()]


def _parse(value, default):
    """답 파일에 문자열로 저장된 목록 칸(sources · gold_pages)을 되살린다."""
    if value is None or value == "":
        return default
    if isinstance(value, str):
        try:
            return json.loads(value)
        except ValueError:
            try:
                return ast.literal_eval(value)
            except (ValueError, SyntaxError):
                return default
    return value


def _key(row: dict) -> tuple:
    return answer_key(row["questionId"], row.get("botName"), row["botVersion"])


def _num(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def dialogue_of(a: dict) -> list[dict] | None:
    """되묻기 대화의 모든 줄 (#291). 한 번만 묻고 끝났거나 turns가 없는 예전 답은 None (질문 · 봇 답과 같아서)."""
    turns = a.get("turns") or []
    if len(turns) <= 2:
        return None
    return [
        {"role": t.get("role"), "text": t.get("text"), "error": t.get("error")}
        for t in turns
    ]


def marked(parts: list) -> list | None:
    """형광펜 (#298): 칠할 조각이 하나라도 있을 때만 [글 조각, 색] 목록. 없으면 None (화면은 글을 그대로 보여 준다)."""
    return parts if any(css for _, css in parts) else None


def legend_of(rows: list[dict], items: list[dict]) -> dict:
    """그 결과에 실제로 칠한 색의 설명. 숫자 대조(detail.grep)가 있는 판정이면 m2 설명, 아니면 m0 설명."""
    used = {
        css
        for it in items
        for parts in (it["answerMarks"], it["goldMarks"])
        for _, css in parts or []
        if css
    }
    return legend(used, any("grep" in (r.get("detail") or {}) for r in rows))


def read_causes(verdicts: Path) -> dict[tuple, dict]:
    """왜 틀렸나 (#358): 판정 파일 옆의 cause.jsonl. 아직 안 돌렸으면 빈 값."""
    f = verdicts.with_name("cause.jsonl")
    if not in_run_folder(verdicts) or not f.is_file():
        return {}
    keep = ("cause", "sure", "by", "brief", "reason", "quote", "goldPages", "steps")
    try:
        return {_key(r): {k: r.get(k) for k in keep} for r in read_jsonl(f)}
    except (OSError, ValueError, KeyError):  # 쓰다 만 파일: 원인만 안 보인다
        return {}


def item(v: dict, a: dict | None, human: str | None, cause: dict | None = None) -> dict:
    """판정 한 줄 + 답 한 줄 → 문항 목록 한 줄."""
    a = a or {}
    gold = a.get("gold_answer")
    gold = gold if gold is None else str(gold)
    rule = (v.get("detail") or {}).get("rule") or {}
    m = v.get("m1") or {}
    sources = [
        {
            "source": s.get("source"),
            "page": s.get("page"),
            "text": (s.get("text") or "")[:2000],
        }
        for s in _parse(a.get("sources"), [])
        if isinstance(s, dict)
    ]
    verdict = v.get("verdict")
    words = mark_words(v)
    return {
        "id": v["questionId"],
        "bot": v.get("botName") or v.get("botVersion"),
        "type": v.get("type") or a.get("type"),
        "question": a.get("question"),
        "answer": a.get("answer"),
        "gold": gold,
        # 형광펜: report.html과 같은 함수로 정한다
        "answerMarks": marked(answer_parts(a.get("answer") or "", words)),
        "goldMarks": marked(gold_parts(gold or "", words)),
        "goldSource": a.get("gold_source"),
        "goldPages": _pages(a.get("gold_pages")),
        "sources": sources,
        "verdict": verdict,
        "binary": VERDICT_TO_BINARY.get(verdict),  # 부분 = 틀림
        "judge": v.get("judge"),
        "escalated": bool(v.get("escalated")),
        "reason": v.get("reason"),
        "missingPoints": v.get("missingPoints") or [],
        "flags": v.get("flags") or [],
        "flagNotes": (v.get("detail") or {}).get("flagNotes") or {},
        "refusal": bool((v.get("checks") or {}).get("refusal")),
        "seconds": m.get("seconds"),
        "costUsd": m.get("cost_usd"),
        "clarifyCount": v.get("clarifyCount") or a.get("clarifyCount") or 0,
        "dialogue": dialogue_of(a),
        "botLatencyMs": _num(a.get("latency_ms")),
        "human": human,
        # 트레이스 · 실행 정보 (#389). 기록에 없으면 None이고 화면은 그 줄을 숨긴다
        "rule": {"grade": rule.get("grade"), "reason": rule.get("reason")}
        if rule
        else None,
        "model": m.get("model"),
        "tokens": (m.get("input_tokens") or 0) + (m.get("output_tokens") or 0) or None,
        "botModel": a.get("llm"),
        "cause": cause,
        "error": a.get(
            "error"
        ),  # 봇이 답을 못 줬다. 판정은 오답 쪽이지만 화면은 따로 보인다
    }


def _pages(value) -> list:
    """정답 쪽은 목록이 약속이지만, 손으로 쓴 파일에는 3이나 "3"처럼 하나만 적히기도 한다."""
    got = _parse(value, [])
    return got if isinstance(got, list) else [got] if type(got) is int else []


def _not_judged(
    answers: dict[tuple, dict], judged: set[tuple]
) -> list[tuple[int, dict]]:
    """(답 순서, 답은 받았지만 판정이 없는 질문)들. 정답이 없거나(채점 안 함), 그 전에 멈췄다. 목록에서 사라지지 않게 넣는다."""
    out = []
    for i, (k, a) in enumerate(answers.items()):
        if k not in judged:
            v = {
                "questionId": a.get("questionId", a.get("id")),
                "botName": a.get("botName"),
                "botVersion": a.get("botVersion"),
            }
            why = "no_gold" if _no_gold(a) else "stopped"
            out.append((i, {**item(v, a, None), "skipped": why}))
    return out


def _no_gold(a: dict) -> bool:
    """정답이 없어 맞춰 볼 것이 없는 질문 (pipeline.run.can_judge와 같은 규칙)."""
    return a.get("type") != "trap" and not str(a.get("gold_answer") or "").strip()


def summarize(rows: list[dict]) -> dict:
    """답 하나당 채점 시간 · 비용 · LLM으로 넘긴 비율 · 판정 실패 수 (judging.md ③)."""
    n = len(rows)
    failed = [
        r
        for r in rows
        if r.get("verdict") is None or "judge_failed" in (r.get("flags") or [])
    ]
    llm = [r for r in rows if r.get("judge") == "llm"]
    m = [r.get("m1") or {} for r in rows]
    secs = [x["seconds"] for x in m if x.get("seconds") is not None]
    costs = [x["cost_usd"] for x in m if x.get("cost_usd") is not None]
    verdicts = Counter(r.get("verdict") for r in rows)
    return {
        "n": n,
        "verdicts": {str(k): c for k, c in verdicts.items()},
        "wrong": sum(verdicts[k] for k in ("contradiction", "hallucination", "missed")),
        "partial": verdicts["partial"],
        "correct": sum(verdicts[k] for k in ("grounded", "unknown_ok", "clarified")),
        "toLlm": len(llm),
        "toLlmRate": round(len(llm) / n, 3) if n else None,
        "judgeFailed": len(failed),
        "secondsPerAnswer": round(sum(secs) / len(secs), 2) if secs else None,
        "costTotalUsd": round(sum(costs), 6) if costs else None,
        "costPerAnswerUsd": round(sum(costs) / len(costs), 6) if costs else None,
        "costComplete": len(costs) == n,  # 비용을 모르는 줄이 있으면 False
        "cachedTries": sum(x.get("cached", 0) for x in m),
    }


def setup_of(rows: list[dict]) -> dict:
    """채점 설정에서 정해 둔 칸만. 실행 안에서 설정이 섞였으면 mixed=True."""
    seen = {
        json.dumps(
            {k: (r.get("m1") or {}).get("setup", {}).get(k) for k in SETUP_KEYS},
            sort_keys=True,
        )
        for r in rows
    }
    first = json.loads(sorted(seen)[0]) if seen else {}
    return {**first, "mixed": len(seen) > 1}


def label_card(rows: list[dict], labels: dict | None) -> dict | None:
    if not labels:
        return None
    paired = pair_labels(rows, labels)
    if not paired:
        return {"n": 0}
    out = recall_precision(paired)
    out["floor"] = FLOOR
    return out


def build_run(
    path: Path,
    answers: dict[tuple, dict],
    labels: dict | None,
    version: str,
    own: bool = False,
) -> dict:
    """own: answers가 이 평가 폴더의 답 파일인가. 그러면 판정이 없는 질문도 답 순서대로 넣는다."""
    rows = read_jsonl(path)
    human = {}
    if labels:
        human = {_key(r): h for r, h in pair_labels(rows, labels)}
    causes = read_causes(path)
    items = [
        item(r, answers.get(_key(r)), human.get(_key(r)), causes.get(_key(r)))
        for r in rows
    ]
    if own:
        order = {k: i for i, k in enumerate(answers)}
        found = [(order.get(_key(r), len(order)), it) for r, it in zip(rows, items)]
        found += _not_judged(answers, set(map(_key, rows)))
        items = [it for _, it in sorted(found, key=lambda x: x[0])]
    return {
        "name": run_name(path),
        "file": path.name,
        "modified": datetime.fromtimestamp(path.stat().st_mtime).strftime(
            "%m/%d %H:%M"
        ),
        "markerVersion": version,
        "cut": cut_short(path),
        "stopped": stop_note(path),
        "bots": sorted({str(r.get("botName") or r.get("botVersion")) for r in rows}),
        # 비교 화면: 이름이 같아도 버전이 다르면 다른 봇이다
        "botVersions": sorted(
            {
                " ".join(str(x) for x in (r.get("botName"), r.get("botVersion")) if x)
                for r in rows
            }
        ),
        "setup": setup_of(rows),
        "summary": summarize(rows),
        "labels": label_card(rows, labels),
        "legend": legend_of(rows, items),
        "items": items,
        "times": read_times(path.parent) if path.name == "verdicts.jsonl" else None,
        **head_of(path),
    }


def _ending(path: Path) -> dict | None:
    """평가가 스스로 끝났으면 {why: 멈춘 까닭 또는 None, left: 못 물어본 수}. 사람이 멈췄으면 None.

    봇이 한 번도 답하지 못하면 report.json이 없어서, 화면이 남긴 times.json의 end를 읽는다."""
    with contextlib.suppress(OSError, ValueError, AttributeError):
        d = json.loads(path.with_name("report.json").read_text(encoding="utf-8"))
        left = (d.get("summary") or {}).get("notAsked") or 0
        return {"why": d.get("stopped"), "left": left}
    with contextlib.suppress(OSError, ValueError, AttributeError):
        d = json.loads(path.with_name(TIMES_FILE).read_text(encoding="utf-8"))
        return d.get("end")
    return None


def cut_short(path: Path) -> bool:
    """중간에 멈춘 검사인가. 사람이 멈췄거나, 봇 · 채점 문제로 스스로 멈췄다."""
    if not in_run_folder(path):
        return False
    end = _ending(path)
    return end is None or bool(end["why"] or end["left"])


def stop_note(path: Path) -> dict:
    """멈춘 까닭(봇 주소 · 키 문제 등)과 못 물어본 질문 수. 사람이 멈췄거나 끝까지 했으면 비어 있다."""
    end = _ending(path) if in_run_folder(path) else None
    if not end or not end["why"]:
        return {}
    return {"why": str(end["why"]).removeprefix("fatal: "), "left": end["left"]}


TIMES_FILE = "times.json"  # marker ui가 돌린 검사의 걸린 시간 (결과 폴더 안)


def times_of(out_dir: Path, started: datetime, seconds: float) -> dict:
    """전체 · 봇 · 채점 시간(초). 그 밖 = 준비 · 다시 묻기 대기 · 되묻기 판단처럼 따로 안 재는 시간."""
    answers = _read_whole_lines(out_dir / "answers.jsonl")
    verdicts = _read_whole_lines(out_dir / "verdicts.jsonl")
    bot = sum(_num(a.get("latency_ms")) or 0 for a in answers) / 1000
    judge = sum((v.get("m1") or {}).get("seconds") or 0 for v in verdicts)
    return {
        "startedAt": started.isoformat(timespec="seconds"),
        "totalSeconds": round(seconds, 1),
        "botSeconds": round(bot, 1),
        "judgeSeconds": round(judge, 1),
        "otherSeconds": round(max(0.0, seconds - bot - judge), 1),
    }


def read_times(folder: Path) -> dict | None:
    try:
        d = json.loads((folder / TIMES_FILE).read_text(encoding="utf-8"))
        return {
            k: float(d[k])
            for k in ("totalSeconds", "botSeconds", "judgeSeconds", "otherSeconds")
        }
    except (OSError, ValueError, KeyError, TypeError):
        return None


def in_run_folder(path: Path) -> bool:
    """한 줄 흐름(marker run)이 만든 결과 폴더의 판정 파일인가 (폴더/verdicts.jsonl)."""
    return path.name == "verdicts.jsonl"


def run_name(path: Path) -> str:
    """검사 목록에 보일 이름. 결과 폴더면 폴더 이름, 아니면 파일 이름."""
    return path.parent.name if in_run_folder(path) else path.stem


def guess_version(path: Path) -> str:
    """채점기 이름. 결과 폴더면 report.json의 markerVersion, 아니면 파일 이름 앞부분(m2_run1 → m2). 모르면 '?'"""
    report = path.with_name("report.json")
    if in_run_folder(path) and report.is_file():
        version = json.loads(report.read_text(encoding="utf-8")).get("markerVersion")
        if version:
            return version
    head = path.stem.split("_")[0]
    return head if head[:1] == "m" else "?"


def head_of(path: Path) -> dict:
    """언제 시작했고 어느 시험지인가. 결과 폴더가 아니거나 못 읽으면 None.

    중간에 멈추면 report.json이 없어서 화면이 남긴 times.json에서 읽는다."""
    d = {}
    for name in ("report.json", TIMES_FILE) if in_run_folder(path) else ():
        with contextlib.suppress(OSError, ValueError):
            d = json.loads(path.with_name(name).read_text(encoding="utf-8"))
            break
    return {"startedAt": d.get("startedAt"), "questionSet": d.get("questionSet")}


def _places():
    """레포인가 설치본인가 + 기준 폴더. 판단은 marker_cli.places() 한 곳에서만 (#241)."""
    from marker_cli import places

    return places()


def _bot_dirs(bots_dir) -> tuple[tuple[Path, bool], ...]:
    if bots_dir is None:
        return _places().bot_dirs
    if isinstance(bots_dir, Path):
        return ((bots_dir, False),)
    return tuple(bots_dir)


def bot_options(bots_dir=None, base: Path | None = None) -> list[dict]:
    """새 검사 화면의 봇 목록. 봇 설정 파일을 그대로 읽고(${이름}을 .env 값으로 바꾸지 않음),
    헤더는 이름만 옮긴다 (값에 키가 있을 수 있어서).

    bots_dir: 폴더 하나, 또는 (폴더, 예시인가) 목록. 없으면 places()의 순서
    (레포: agent/connect/bots, 설치본: 지금 폴더의 bots/ 먼저, 예시 봇은 뒤에)."""
    base = _places().base if base is None else base
    bots = []
    for folder, example in _bot_dirs(bots_dir):
        if not folder.is_dir():
            continue
        for f in sorted(folder.glob("*.json")):
            try:
                b = json.loads(f.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            bots.append(_bot_option(f, b, base, example))
    state = _bot_state(base)
    recent = {k: i for i, k in enumerate(state["recent"])}
    bots = [b for b in bots if _bot_key(b["full"], base) not in state["hidden"]]
    # sorted는 순서가 같으면 원래 순서를 지킨다: 안 쓴 봇은 예전 순서 그대로 뒤에
    return sorted(
        bots, key=lambda b: recent.get(_bot_key(b["full"], base), len(recent))
    )


def _my_bots(base: Path) -> Path:
    """봇 추가가 설정 파일을 만드는 폴더. 여기 있는 파일만 옮길 수 있다."""
    from marker_cli import BOTS_FOLDER

    return base / BOTS_FOLDER


def _bot_key(full, base: Path) -> str:
    """bots/state 파일에 적는 이름. 들어 있는 봇은 레포 폴더가 달라도(worktree) 같은 봇이라 파일 이름만 쓴다."""
    f = Path(full)
    return f.name if f.parent == _my_bots(base) else f"builtin/{f.name}"


def _state_file(base: Path) -> Path:
    # .json으로 끝나면 봇 설정으로 읽힌다
    return _my_bots(base) / ".list-state"


def _bot_state(base: Path) -> dict:
    """봇 목록의 순서(recent, 최근 것이 앞) · 뺀 봇(hidden) · 시험지 순서(questions). 파일이 없거나 깨져도 목록은 떠야 한다."""
    try:
        d = json.loads(_state_file(base).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        d = {}
    d = d if isinstance(d, dict) else {}
    return {
        k: [x for x in d[k] if isinstance(x, str)] if isinstance(d.get(k), list) else []
        for k in ("recent", "hidden", "questions")
    }


def _save_state(base: Path, state: dict) -> None:
    f = _state_file(base)
    f.parent.mkdir(parents=True, exist_ok=True)
    tmp = f.with_name(f.name + ".tmp")
    tmp.write_text(json.dumps(state, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(f)


NOTE_MAX = 500


def _notes_file(base: Path) -> Path:
    return _my_bots(base) / ".notes"


def bot_notes(base: Path | None = None) -> dict[str, str]:
    """봇 메모: 코드 위치 · 켜 둔 옵션. 이 PC에만 두고, 수정 요청을 복사할 때만 쓴다.

    봇 설정 파일이 없는 지난 평가의 봇도 있어서 "이름 버전"으로 찾는다."""
    base = _places().base if base is None else base
    try:
        d = json.loads(_notes_file(base).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    d = d if isinstance(d, dict) else {}
    return {k: v for k, v in d.items() if isinstance(v, str) and v}


def save_note(bot, text, base: Path | None = None) -> dict:
    """봇 메모 하나를 바꾼다. 비우면 지운다."""
    base = _places().base if base is None else base
    bot, text = str(bot), str(text or "").strip()
    if len(text) > NOTE_MAX:
        return {"ok": False, "error": f"메모는 {NOTE_MAX}자까지 적을 수 있어요"}
    notes = {**bot_notes(base), bot: text}
    f = _notes_file(base)
    tmp = f.with_name(f.name + ".tmp")
    try:
        f.parent.mkdir(parents=True, exist_ok=True)
        kept = {k: v for k, v in notes.items() if v}
        tmp.write_text(json.dumps(kept, ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.replace(f)
    except OSError:
        return {"ok": False, "error": "메모를 저장하지 못했어요"}
    return {"ok": True, "text": text}


def mark_used(full, base: Path) -> None:
    """방금 쓴 봇을 목록 맨 위로. 못 적어도 순서만 그대로라 넘어간다."""
    state, key = _bot_state(base), _bot_key(full, base)
    state["recent"] = [key, *(k for k in state["recent"] if k != key)][:50]
    with contextlib.suppress(OSError):
        _save_state(base, state)


def mark_questions(path: str, base: Path) -> None:
    """방금 쓰거나 추가한 시험지를 목록 맨 위로 (path는 base에서 본 짧은 경로)."""
    state = _bot_state(base)
    state["questions"] = [path, *(k for k in state["questions"] if k != path)][:50]
    with contextlib.suppress(OSError):
        _save_state(base, state)


def remove_bot(full, bots_dir=None, base: Path | None = None) -> dict:
    """봇 목록의 x (#346). 파일은 지우지 않는다.

    base/bots/의 봇은 설정 파일을 bots/.trash로 옮기고, MARKER에 들어 있는 봇은 팀이 같이 쓰는 파일이라 목록에서만 뺀다."""
    base = _places().base if base is None else base
    bot = next((b for b in bot_options(bots_dir, base) if b["full"] == full), None)
    if bot is None:
        return {
            "ok": False,
            "error": "봇 설정 파일이 없어졌어요. 창을 다시 열어 주세요",
        }
    f, state, key = Path(full), _bot_state(base), _bot_key(full, base)
    try:
        if bot["mine"]:
            trash = f.parent / TRASH
            trash.mkdir(exist_ok=True)
            to, n = trash / f.name, 2
            while to.exists():
                to, n = trash / f"{f.stem}-{n}{f.suffix}", n + 1
            f.rename(to)
        else:
            state["hidden"].append(key)
            _save_state(base, state)
    except OSError:
        return {"ok": False, "error": "빼지 못했어요. 잠시 뒤에 다시 해 주세요"}
    return {"ok": True, "bots": bot_options(bots_dir, base)}


def _bot_option(f: Path, b: dict, base: Path, example: bool) -> dict:
    return {
        "file": f.name,
        "full": str(f),
        "example": example,
        "mine": f.parent == _my_bots(base),
        "path": f.relative_to(base).as_posix() if f.is_relative_to(base) else str(f),
        "name": b.get("name", ""),
        "version": b.get("version", ""),
        "url": b.get("url", ""),
        "timeoutSec": b.get("timeout_sec"),
        "headers": sorted((b.get("headers") or {}).keys()),
        "keys": _key_names(b.get("headers")),
        "profile": clean_profile(b.get("profile")),
    }


def _key_names(headers) -> list[str]:
    """헤더 값에 적힌 ${이름}들. .env에 적은 이름만이고 값은 읽지 않는다."""
    from connect.http_bot import ENV_RE

    values = headers.values() if isinstance(headers, dict) else ()
    return sorted({n for v in values for n in ENV_RE.findall(str(v))})


# 봇 설명서 (docs/data-format.md "봇 설명서"). 모두 선택이고, 봇에게는 보내지 않는다
PROFILE_KEYS = ("topic", "audience", "must", "must_not", "instructions")
PROFILE_MAX = 1000
INSTRUCTIONS_MAX = 4000  # 지시문만 더 길게 (server/routes/bots.py와 같다)


def clean_profile(p) -> dict:
    """아는 칸의 글자만, 앞뒤 빈칸을 떼고 남긴다. 빈 칸은 뺀다."""
    p = p if isinstance(p, dict) else {}
    out = {k: p[k].strip() for k in PROFILE_KEYS if isinstance(p.get(k), str)}
    return {k: v for k, v in out.items() if v}


def save_profile(full, profile, bots_dir=None, base: Path | None = None) -> dict:
    """봇 설정 파일의 profile 칸만 바꾼다. 다른 칸(${이름} 포함)은 그대로 둔다.

    full: 화면이 고른 봇 파일. 봇 목록에 있는 파일만 고친다 (예시 봇은 설치 폴더 안이라 안 고침)."""
    bot, error = _my_bot(full, bots_dir, base)
    if error:
        return error
    # must · must_not은 화면에 칸이 없다. 전에 적어 둔 값이 저장할 때 지워지지 않게 이어 붙인다
    old = {k: v for k, v in bot["profile"].items() if k in ("must", "must_not")}
    profile = clean_profile({**old, **(profile if isinstance(profile, dict) else {})})
    for k, v in profile.items():
        most = INSTRUCTIONS_MAX if k == "instructions" else PROFILE_MAX
        if len(v) > most:
            what = "지시문은" if k == "instructions" else "한 항목에"
            return {"ok": False, "error": f"{what} {most:,}자까지 적을 수 있어요"}
    if profile == bot["profile"]:
        return {"ok": True, "profile": profile}
    return _write_bot(Path(full), "profile", profile) or {
        "ok": True,
        "profile": profile,
    }


WAIT_MAX = 3600


def save_timeout(full, seconds, bots_dir=None, base: Path | None = None) -> dict:
    """봇 설정 파일의 timeout_sec(응답 대기, 초)만 바꾼다. None이면 지워서 기본값을 쓴다."""
    _, error = _my_bot(full, bots_dir, base)
    if error:
        return error
    if seconds is None:  # 비우면 기본값
        return _write_bot(Path(full), "timeout_sec", None) or {"ok": True}
    if type(seconds) not in (int, float) or not 0 < seconds <= WAIT_MAX:
        return {"ok": False, "error": f"응답 대기는 {WAIT_MAX}초까지예요"}
    return _write_bot(Path(full), "timeout_sec", seconds) or {"ok": True}


def _my_bot(full, bots_dir, base) -> tuple[dict | None, dict | None]:
    """(고쳐도 되는 봇, 못 고치는 까닭). 봇 목록에 있고 예시가 아닌 파일만."""
    bot = next((b for b in bot_options(bots_dir, base) if b["full"] == full), None)
    if bot is None:
        error = "봇 설정 파일이 없어졌어요. 창을 다시 열어 주세요"
    elif bot["example"]:
        error = "예시 봇은 고칠 수 없어요"
    else:
        return bot, None
    return None, {"ok": False, "error": error}


def _write_bot(f: Path, key: str, value) -> dict | None:
    """봇 설정 파일에서 한 칸만 바꾼다 (빈 값이면 칸을 뺀다). 잘 되면 None, 아니면 까닭."""
    tmp = f.with_name(f.name + ".tmp")
    try:
        data = json.loads(f.read_text(encoding="utf-8"))
        if value:
            data[key] = value
        else:
            data.pop(key, None)
        tmp.write_text(
            json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        tmp.replace(f)  # 쓰다가 멈춰도 원래 파일이 깨지지 않게
    except (OSError, ValueError):
        tmp.unlink(missing_ok=True)
        return {"ok": False, "error": f"{f.name}에 저장하지 못했어요"}
    return None


KEY_NAME = re.compile(r"[A-Z][A-Z0-9_]{0,59}")  # .env에 적는 이름 모양


def _bot_config(form) -> dict:
    """봇 추가 창에 적은 값 → 봇 설정. 값이 이상하면 ValueError(화면에 보일 문구, 적은 값은 넣지 않음)."""
    form = form if isinstance(form, dict) else {}
    v = {k: " ".join(x.split()) for k, x in form.items() if isinstance(x, str)}
    name, version, url = v.get("name"), v.get("version") or "v1", v.get("url")
    if not name:
        raise ValueError("봇 이름을 적어 주세요")
    if len(name) > 60 or len(version) > 60:
        raise ValueError("이름과 버전은 60자까지 적을 수 있어요")
    if not url:
        raise ValueError("봇 주소를 적어 주세요")
    try:
        u = urlsplit(url)
        good = u.scheme in ("http", "https") and u.hostname and " " not in url
        _ = u.port  # 포트가 숫자가 아니면 ValueError
    except ValueError:
        good = False
    if not good:
        raise ValueError(
            "봇 주소는 http:// 또는 https://로 시작해요. 예: http://localhost:8000/chat"
        )
    if u.username or u.password:
        raise ValueError("주소에 아이디나 비밀번호를 넣지 마세요")
    bot = {"name": name, "version": version, "url": url}
    if v.get("key"):
        if not KEY_NAME.fullmatch(v["key"]):
            raise ValueError(
                "키 값이 아니라 .env에 적은 이름을 적어 주세요. 예: MY_BOT_KEY"
            )
        bot["headers"] = {"Authorization": f"Bearer ${{{v['key']}}}"}
    bot["request"] = {"question_field": v.get("question") or "message"}
    if v.get("answer"):
        bot["response"] = {"answer_path": v["answer"]}
    return bot


def add_bot(form, bots_dir=None, base: Path | None = None) -> dict:
    """새 검사의 "봇 추가" (#346): base/bots/에 봇 설정 파일을 만들고 새 봇 목록을 돌려준다.

    키 값은 받지 않는다 (.env에 적은 이름만). 있는 파일은 덮어쓰지 않는다.
    bots/는 레포에서 .gitignore라 커밋에 딸려 가지 않는다."""
    base = _places().base if base is None else base
    try:
        bot = _bot_config(form)
    except ValueError as e:
        return {"ok": False, "error": str(e)}
    same = (bot["name"], bot["version"])
    if any((b["name"], b["version"]) == same for b in bot_options(bots_dir, base)):
        return {
            "ok": False,
            "error": "이름과 버전이 같은 봇이 이미 있어요. 버전을 다르게 적어 주세요",
        }
    folder = _my_bots(base)
    stem = re.sub(r"[^\w.-]+", "-", "-".join(same)).strip("-.") or "bot"
    f, n = folder / f"{stem}.json", 2
    while f.exists():
        f, n = folder / f"{stem}-{n}.json", n + 1
    try:
        folder.mkdir(parents=True, exist_ok=True)
        with f.open("x", encoding="utf-8") as fp:
            fp.write(json.dumps(bot, ensure_ascii=False, indent=2) + "\n")
    except OSError:
        return {"ok": False, "error": f"{folder.name} 폴더에 저장하지 못했어요"}
    mark_used(f, base)
    return {"ok": True, "full": str(f), "bots": bot_options(bots_dir, base)}


CHECK_QUESTION = "안녕하세요"
CHECK_WAIT = 90  # 초. 느린 봇(답 하나에 70초쯤)도 기다린다


def check_bot(form, *, env=None, asker=None) -> dict:
    """봇 추가 창의 "연결 확인" (#346): 저장하지 않고 질문 하나만 보내 본다.

    안 되면 무엇을 고치면 되는지(error)와 고칠 칸(field)을 준다. detail은 connect.http_bot이 키 · 주소를 가린 문구."""
    from http.client import HTTPException

    from connect.http_bot import (
        BotBadResponseError,
        BotConfigError,
        BotError,
        BotFatalError,
        ask,
    )

    form = form if isinstance(form, dict) else {}
    try:
        # 이름과 버전은 연결과 상관없어서 아직 안 적었어도 확인할 수 있다
        bot = _bot_config({**form, "name": "확인", "version": ""})
    except ValueError as e:
        return {"ok": False, "error": str(e)}
    bot.update(timeout_sec=CHECK_WAIT, max_attempts=1)

    def no(error, field=None, detail=None):
        return {"ok": False, "error": error, "field": field, "detail": detail}

    try:
        r = (asker or ask)(bot, CHECK_QUESTION, env=env)
    except BotConfigError:
        return no(
            "이 키 이름이 .env에 없어요. .env에 넣고 marker ui를 다시 열어 주세요",
            "key",
        )
    except BotFatalError as e:
        why = str(e)
        if e.status in (401, 403):
            return no(
                "봇이 키를 받아 주지 않았어요. 키 이름과 .env의 값을 확인해 주세요",
                "key",
                why,
            )
        if e.status in (404, 405):
            return no(
                "이 주소에는 질문을 받는 곳이 없어요. 주소 끝부분(/chat 같은)을 확인해 주세요",
                "url",
                why,
            )
        if e.status in (400, 422):
            return no(
                "봇이 질문을 알아듣지 못했어요. 질문을 담을 칸 이름을 적어 주세요",
                "question",
                why,
            )
        return no("봇이 질문을 받지 않았어요. 주소를 확인해 주세요", "url", why)
    except BotBadResponseError as e:
        why = str(e)
        if why.startswith("JSON이 아님"):
            return no(
                "답이 오긴 했는데 봇의 답이 아닌 것 같아요. 주소를 확인해 주세요",
                "url",
                why,
            )
        return no(
            "연결은 됐는데 답을 못 읽었어요. 답이 담긴 칸 이름을 적어 주세요",
            "answer",
            why,
        )
    except (BotError, HTTPException, OSError, ValueError) as e:
        why = str(e)
        if "timed out" in why:
            return no(f"봇이 {CHECK_WAIT}초 안에 답하지 않았어요")
        if isinstance(e, BotError) and re.search(r"실패: \d{3} ", why):
            return no("봇이 지금 답할 수 없대요. 잠시 뒤에 다시 해 주세요", None, why)
        return no(
            "봇에 연결할 수 없어요. 봇이 켜져 있는지, 주소가 맞는지 확인해 주세요",
            "url",
        )
    answer = " ".join(r["answer"].split())
    if not answer:
        return no("연결은 됐는데 봇이 빈 답을 보냈어요", "answer")
    short = answer[:80] + ("…" if len(answer) > 80 else "")
    return {
        "ok": True,
        "message": f"연결됐어요 ({r['latency_ms'] / 1000:.1f}초)",
        "detail": f"봇의 답: {short}",
    }


def _picked_bot(bots: list[dict], opts: dict) -> dict:
    """화면에서 고른 봇. 파일 경로(full)로 찾는다: 창을 연 뒤 봇 파일이 늘면 번호가 밀려 다른 봇에 묻게 된다."""
    if opts.get("full"):
        bot = next((b for b in bots if b["full"] == opts["full"]), None)
        if bot is None:
            raise ValueError("봇 설정 파일이 없어졌어요. 창을 다시 열어 주세요")
        return bot
    try:
        return bots[int(opts.get("bot"))]
    except (TypeError, ValueError, IndexError):
        raise ValueError("봇을 골라 주세요") from None


def setup_options(bots_dir=None) -> dict:
    """새 검사 화면(#235)에 넣는 값: 봇 목록 · 최종 채점기 · 모델 (marker run의 기본값).

    채점기는 고르게 하지 않는다 (#355). judges는 예전 결과의 채점기 이름을 보여 줄 때만 쓴다.
    """
    from pipeline.run import (
        DEFAULT_EFFORT,
        DEFAULT_JUDGE,
        DEFAULT_MODEL,
        JUDGES,
    )

    return {
        "bots": bot_options(bots_dir),
        "notes": bot_notes(),
        "judges": [{"name": n, "label": JUDGE_NAMES.get(n, n)} for n in JUDGES],
        "defaultJudge": DEFAULT_JUDGE,
        "model": DEFAULT_MODEL,
        "effort": DEFAULT_EFFORT,
        "command": _places().command,  # 레포 uv run marker, 설치본 marker
    }


QSET_FILES = 40  # 시험지 화면에 올릴 질문 파일 수 한도
QSET_ROWS = 500  # 파일 하나에서 보여 줄 문항 수 한도 (화면이 무거워지지 않게)


def _first_row(f: Path) -> dict | None:
    if f.suffix.lower() == ".csv":
        from connect.run_ask import load_questions

        try:
            return next(iter(load_questions(f)), None)
        except (OSError, ValueError):
            return None
    try:
        with f.open(encoding="utf-8") as fh:
            line = next((x for x in fh if x.strip()), "")
        row = json.loads(line)
    except (OSError, ValueError):
        return None
    return row if isinstance(row, dict) else None


def is_question_file(f: Path) -> bool:
    """marker run이 읽는 질문 파일인가: 첫 줄에 id와 글자 질문(text 또는 question)이 있다 (connect.run_ask와 같은 규칙)."""
    row = _first_row(f)
    q = row and (row.get("text") or row.get("question"))
    return bool(row and row.get("id") is not None and isinstance(q, str))


def _key_types(folder: Path) -> dict[str, dict]:
    """같은 폴더의 열쇠 파일(첫 줄에 id · kind)에서 문항 종류를 가져온다. 시험지에는 type이 없어서 (data-format.md)."""
    out = {}
    for f in folder.glob("*.jsonl"):
        row = _first_row(f)
        if not (row and "kind" in row and "id" in row):
            continue
        for r in read_jsonl(f):
            out[str(r.get("id"))] = {"type": r.get("type"), "kind": r.get("kind")}
    return out


def _question_files(base: Path) -> list[Path]:
    """base/data/ 아래 질문 파일 (결과 폴더 data/runs/는 빼고), 이름 순서."""
    root = base / "data"
    if not root.is_dir():
        return []
    return sorted(
        f
        for f in root.rglob("*")
        if f.suffix.lower() in (".jsonl", ".csv")
        and "runs" not in f.relative_to(root).parts[:1]
        and is_question_file(f)
    )


def _file_mark(f: Path) -> str:
    """검토하는 사이에 파일이 바뀌었는지 보는 표시. 줄 번호로 빼고 고치므로 바뀌면 다시 읽어야 한다."""
    return hashlib.sha256(f.read_bytes()).hexdigest()[:16]


def question_sets(base: Path | None = None) -> list[dict]:
    """시험지 화면: base/data/ 아래 질문 파일들 (결과 폴더 data/runs/는 빼고). 정답 · 필수/곁가지 · 근거 쪽."""
    from connect.run_ask import load_questions

    base = _places().base if base is None else base
    recent = {k: i for i, k in enumerate(_bot_state(base)["questions"])}
    files = sorted(  # 최근에 쓴 것부터, 안 쓴 것은 이름 순서 그대로
        _question_files(base),
        key=lambda f: recent.get(f.relative_to(base).as_posix(), len(recent)),
    )[:QSET_FILES]
    sets = []
    for f in files:
        try:
            rows = load_questions(f)
            keys = _key_types(f.parent)
        except (OSError, ValueError):  # 중간에 깨진 줄이 있으면 그 파일은 빼고
            continue
        sets.append(
            {
                "name": f.stem,
                "path": f.relative_to(base).as_posix(),
                "dir": f.parent.relative_to(base).as_posix(),
                "n": len(rows),
                "mark": _file_mark(f),
                "truncated": len(rows) > QSET_ROWS,
                # 봇이 되물으면 줄 조건이 적힌 질문 수 (connect/clarify.py가 읽는 칸)
                "conditions": sum(
                    bool(str(r.get("clarifyWith") or "").strip()) for r in rows
                ),
                "rows": [_question_row(r, keys) for r in rows[:QSET_ROWS]],
            }
        )
    return sets


def _question_row(r: dict, keys: dict) -> dict:
    key = keys.get(str(r.get("id")), {})
    facts = r.get("goldFacts") if isinstance(r.get("goldFacts"), list) else []
    return {
        "id": str(r.get("id")),
        "type": r.get("type") or key.get("type"),
        "kind": key.get("kind"),
        "text": r.get("text") or r.get("question"),
        "gold": str(r.get("gold_answer") or ""),
        "source": r.get("gold_source") or "",
        "pages": _pages(r.get("gold_pages")),
        "facts": [
            [str(g.get("text", "")), bool(g.get("required"))]
            for g in facts
            if isinstance(g, dict)
        ],
    }


LOOK_FILE = (
    Path.home() / ".marker" / "ui.json"
)  # 옵션 창의 보기 설정. 창을 다시 열어도 남게
LOOK = {
    "theme": ("dark", "darkplus", "light"),
    "face": ("pretendard", "noto", "nanum", "system"),
    "font": ("13", "14", "15", "16", "18", "20"),
}


def _clean_look(d) -> dict:
    """아는 칸 · 아는 값만 남긴다 (깨진 파일 · 옛 파일이어도 화면은 떠야 한다)."""
    d = d if isinstance(d, dict) else {}
    out = {k: d[k] for k, ok in LOOK.items() if d.get(k) in ok}
    if isinstance(d.get("compact"), bool):
        out["compact"] = d["compact"]
    return out


def load_look(path: Path | None = None) -> dict:
    try:
        d = json.loads((path or LOOK_FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    look = _clean_look(d)
    # 예전 파일(v 없음)의 14는 고른 값이 아니라 그때 기본값이다. 새 기본(16)이 보이게 뺀다
    if look.get("font") == "14" and "v" not in d:
        del look["font"]
    return look


def save_look(look, path: Path | None = None) -> bool:
    path = path or LOOK_FILE
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({**_clean_look(look), "v": 2}), encoding="utf-8")
    except OSError:
        return False
    return True


def about() -> dict:
    """옵션 창 · 아래 줄에 보일 실제 값 (버전 · 폴더 · PDF 엔진)."""
    import platform
    from importlib.metadata import PackageNotFoundError, version

    from evidence.reader import available_engine

    try:
        ver = version("marker")
    except PackageNotFoundError:
        ver = "?"
    here = _places()
    return {
        "version": ver,
        "python": platform.python_version(),
        "folder": here.base.name,
        "base": str(here.base),
        "runs": str(here.runs_dir),
        "pdf": available_engine(),
    }


def document_files(base: Path | None = None) -> list[dict]:
    """문서 화면: base/data/ 아래 PDF 목록 (결과 폴더 data/runs/는 빼고). 여기서는 이름만, 읽기는 read_document."""
    base = _places().base if base is None else base
    root = base / "data"
    linked, owners = _linked_docs(base), _doc_bots(base)
    if not root.is_dir():
        return [*linked]
    return [
        {
            "name": f.stem,
            "path": f.relative_to(base).as_posix(),
            "dir": f.parent.relative_to(base).as_posix(),
            **owners.get(f.relative_to(base).as_posix(), {}),
        }
        for f in sorted(root.rglob("*"))
        if f.suffix.lower() == ".pdf" and "runs" not in f.relative_to(root).parts[:1]
    ] + linked


LINK_MAX = 10000  # 연결한 폴더에서 보는 PDF 수. C드라이브 전체를 골라도 끝나게
LINK_SECONDS = 20
_LINKED: dict[str, dict[str, tuple[dict, list[dict]]]] = {}  # base → 봇 → (폴더, 문서)


def _link_file(base: Path) -> Path:
    """봇 이름 → 문서 폴더. 이 PC의 경로라서 봇 설정 파일이 아니라 커밋되지 않는 data/에 둔다."""
    return base / "data" / ".doc-folders.json"


def _doc_folders(base: Path) -> dict[str, str]:
    try:
        got = json.loads(_link_file(base).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    got = got if isinstance(got, dict) else {}
    return {b: p for b, p in got.items() if isinstance(p, str) and p}


def _bots_file(base: Path) -> Path:
    return base / "data" / ".doc-bots.json"


def _doc_bots(base: Path) -> dict[str, dict]:
    """ "문서 추가"로 넣은 문서가 어느 봇의 것인지: 문서 경로 → {bots: [봇 이름]}. 이 PC에만 남는다."""
    try:
        got = json.loads(_bots_file(base).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    got = got if isinstance(got, dict) else {}
    return {p: {"bots": [str(b) for b in x]} for p, x in got.items() if type(x) is list}


def _own_docs(bot: str, paths: list[str], base: Path) -> None:
    owners = {p: x["bots"] for p, x in _doc_bots(base).items()}
    for p in paths:
        owners[p] = list(dict.fromkeys([*owners.get(p, []), bot]))
    _bots_file(base).write_text(
        json.dumps(owners, ensure_ascii=False, indent=1), encoding="utf-8"
    )


def _linked_docs(base: Path) -> list[dict]:
    """훑어 둔 문서. 두 봇이 같은 폴더를 쓰면 한 번만 나오고 bots에 둘 다 적힌다."""
    out: dict[str, dict] = {}
    for bot, (_, docs) in _LINKED.get(str(base), {}).items():
        for d in docs:
            out.setdefault(d["path"], {**d, "bots": []})["bots"].append(bot)
    return list(out.values())


def _scan_folder(root: Path, skip: Path) -> tuple[list[tuple[Path, str]], bool]:
    """폴더 아래 PDF의 (경로, 고친 표시)와, 너무 많아서 멈췄는지. 못 여는 폴더 · 숨은 폴더 · skip은 지나간다."""
    out, todo, end = [], [str(root)], time.monotonic() + LINK_SECONDS
    while todo:
        here = todo.pop()
        try:
            with os.scandir(here) as it:
                for e in it:
                    if len(out) >= LINK_MAX or time.monotonic() > end:
                        return sorted(out), True
                    if e.name.startswith((".", "$", "~$")):
                        continue
                    try:
                        if e.is_dir(follow_symlinks=False):
                            if Path(e.path) != skip:
                                todo.append(e.path)
                        elif e.name.lower().endswith(".pdf"):
                            st = e.stat()
                            v = f"{st.st_mtime_ns}-{st.st_size}"
                            out.append((Path(e.path), v))
                    except OSError:
                        continue
        except OSError:
            continue
    return sorted(out), False


def linked_documents(sig: str, bot: str | None, base: Path) -> dict:
    """봇에 연결한 폴더를 다시 훑는다 (bot이 None이면 모두). 화면이 가진 목록(sig)과 같으면 documents는 안 보낸다.

    파일은 읽기만 한다. 폴더가 없어졌으면 gone만 알리고 연결은 남긴다 (USB를 다시 꽂으면 돌아온다)."""
    links, kept = _doc_folders(base), _LINKED.get(str(base), {})
    now = {}
    for b, path in links.items():
        if bot not in (None, b) and b in kept and kept[b][0]["path"] == path:
            now[b] = kept[b]
            continue
        root, docs = Path(path), []
        folder = {"path": path, "name": root.name or path, "gone": not root.is_dir()}
        if not folder["gone"]:
            files, more = _scan_folder(root, base / "data" / "runs")
            for f, v in files:
                rel = f.parent.relative_to(root).as_posix()
                docs.append(
                    {
                        "name": f.stem,
                        "path": f.as_posix(),
                        "dir": folder["name"] + ("" if rel == "." else "/" + rel),
                        "linked": True,
                        "v": v,
                    }
                )
            folder |= {"n": len(files), "more": more}
        now[b] = (folder, docs)
    _LINKED[str(base)] = now
    every = document_files(base)
    mark = hashlib.sha1(json.dumps(every).encode()).hexdigest()
    return {
        "folders": {b: folder for b, (folder, _) in now.items()},
        "sig": mark,
        "documents": None if mark == sig else every,
    }


def link_folder(bot: str, path: str | None, base: Path) -> dict:
    """문서 화면의 "문서 폴더 연결"(path) · "연결 끊기"(None). 다음에 창을 열어도 남는다. 폴더 안의 파일은 안 건드린다."""
    links = _doc_folders(base)
    try:
        if not bot:
            raise ValueError("봇을 먼저 골라 주세요")
        if path is None:
            links.pop(bot, None)
        elif not Path(path).is_dir():
            raise ValueError("폴더를 찾을 수 없어요")
        else:
            links[bot] = str(Path(path))
        f = _link_file(base)
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps(links, ensure_ascii=False, indent=1), encoding="utf-8")
    except ValueError as e:
        return {"error": str(e)}
    except OSError as e:
        return {"error": f"연결을 저장하지 못했어요 ({type(e).__name__})"}
    return linked_documents("", bot, base)


BIG_DOC = 150  # 이보다 쪽이 많으면 따로 읽고, 화면은 그동안 보이는 쪽만 먼저 받는다
_DOCS: dict[
    str, dict
] = {}  # 연 문서 → {key, n, pages(다 읽기 전에는 None), error}. 창이 떠 있는 동안만
_DOC_LOCK = threading.Lock()  # PyMuPDF는 스레드 여럿이 한꺼번에 쓰면 안 된다


def _read_pages(f: Path) -> list[dict]:
    """모든 쪽의 글 + OCR이 필요한 쪽 표시 (evidence.reader 규칙). 그림까지 봐서 1,800쪽이면 10초쯤 걸린다."""
    from evidence.reader import read_pdf

    return [
        {
            "page": p["page"],
            "text": p["text"].strip(),
            "ocr": p["scan"]["needs_ocr"] or p["scan"]["image_rich"],
            "why": p["scan"]["reason"]
            or (["그림이 많은 쪽"] if p["scan"]["image_rich"] else []),
        }
        for p in read_pdf(f, tables=False)
    ]


def _peek_pages(f: Path, pages=()) -> tuple[int, dict[int, str]]:
    """(쪽 수, 고른 쪽의 글). 그 쪽만 읽어서 문서가 커도 바로 나온다. 글은 _read_pages와 같다."""
    from evidence.reader import available_engine

    with _DOC_LOCK:
        if available_engine() == "pymupdf":
            import pymupdf

            with pymupdf.open(f) as doc:
                n = len(doc)
                got = {p: doc[p - 1].get_text() for p in pages if 1 <= p <= n}
        else:
            from pypdf import PdfReader

            with f.open("rb") as fp:
                doc = PdfReader(fp).pages
                n = len(doc)
                got = {p: doc[p - 1].extract_text() or "" for p in pages if 1 <= p <= n}
    return n, {p: x.strip() for p, x in got.items()}


def _read_big(f: Path, rec: dict) -> None:
    """큰 문서는 다른 프로세스에서 읽는다: 읽는 동안에도 창이 안 멈추고 보이는 쪽을 먼저 받게."""
    code = (
        "import json,sys;from pathlib import Path;sys.path.insert(0,sys.argv[1]);"
        "from ui.dashboard import _read_pages;x=_read_pages(Path(sys.argv[2]));"
        "print();print(json.dumps(x))"
    )
    try:
        out = subprocess.run(
            [sys.executable, "-c", code, str(Path(__file__).parents[1]), str(f)],
            capture_output=True,
            check=True,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        ).stdout
        rec["pages"] = json.loads(out.decode("ascii", "replace").splitlines()[-1])
    except (OSError, subprocess.CalledProcessError, ValueError, IndexError):
        rec["error"] = "파일을 끝까지 읽지 못했어요"


def read_document(path: str, base: Path | None = None) -> dict:
    """PDF 하나를 읽고 {n: 쪽 수, wait: 아직 읽는 중, hard: 못 읽는 쪽 · 그림이 많은 쪽}만 준다. LLM · 키 없이.

    글은 여기 두고 document_rows · document_text · document_find가 필요한 만큼만 화면에 보낸다.
    목록에 있는 파일만 연다. 표 찾기는 쪽당 0.3초라 끈다 (채점이 읽는 글은 표가 정리돼 있어 조금 다를 수 있다)."""
    base = _places().base if base is None else base
    if path not in {d["path"] for d in document_files(base)}:
        return {"error": "data/ 아래에 없는 문서예요"}
    f = base / path
    try:
        key = f.stat().st_mtime_ns
    except OSError:  # 연결한 폴더에서 방금 지웠거나 옮긴 파일
        return {"error": "파일이 지워졌거나 옮겨졌어요"}
    rec = _DOCS.get(str(f))
    if rec is None or rec["key"] != key:
        try:
            n, _ = _peek_pages(f)
            pages = None
            if n <= BIG_DOC:
                with _DOC_LOCK:
                    pages = _read_pages(f)
        except (
            Exception
        ) as e:  # 깨진 파일 · 암호 걸린 파일: 화면에 "읽기 실패"로 보인다
            return {"error": f"파일을 열지 못했어요 ({type(e).__name__})"}
        rec = _DOCS[str(f)] = {"key": key, "n": n, "pages": pages, "error": None}
        if pages is None:
            threading.Thread(target=_read_big, args=(f, rec), daemon=True).start()
    if rec["error"]:
        return {"error": rec["error"]}
    return {
        "n": rec["n"],
        "wait": rec["pages"] is None,
        "hard": [
            {"page": p["page"], "why": p["why"]} for p in rec["pages"] or [] if p["ocr"]
        ],
    }


def _doc_texts(path: str, pages: list[int], base: Path | None) -> dict[int, str]:
    """read_document로 연 문서에서 고른 쪽의 글."""
    f = (_places().base if base is None else base) / path
    rec = _DOCS[str(f)]
    if rec["pages"] is None:
        return _peek_pages(f, pages)[1]
    return {p: rec["pages"][p - 1]["text"] for p in pages if 1 <= p <= rec["n"]}


def document_text(path: str, page: int, base: Path | None = None) -> dict:
    return {"text": _doc_texts(path, [page], base)[page]}


def page_image(path: str, page: int, base: Path | None = None) -> bytes | None:
    """오른쪽 원문에 보일 그 쪽의 그림(PNG). PyMuPDF가 없으면 None이고 화면은 글로 보여 준다."""
    from evidence.reader import available_engine

    if available_engine() != "pymupdf":
        return None
    import pymupdf

    f = (_places().base if base is None else base) / path
    with _DOC_LOCK, pymupdf.open(f) as doc:
        if not 1 <= page <= len(doc):
            return None
        return doc[page - 1].get_pixmap(dpi=220).tobytes("png")


def document_page(
    path: str, page: int, gold: str = "", question: str = "", base: Path | None = None
) -> dict:
    """원문 한 쪽: {n: 쪽 수, text, image: 그림이 있나, marks: 정답을 칠할 네모}. 목록에 있는 문서만 연다."""
    from evidence.highlight import highlight_page

    base = _places().base if base is None else base
    opened = read_document(path, base)
    if opened.get("error"):
        return opened
    if not 1 <= page <= opened["n"]:
        return {"error": f"이 문서는 {opened['n']}쪽까지 있어요"}
    text = _doc_texts(path, [page], base)[page]
    lines, marks = [], []
    if gold and text:
        with _DOC_LOCK:
            # 근거 문장이 기록에 없어서 정답과 맞는 줄을 찾는다. 확실하지 않으면 안 칠한다
            found = highlight_page(base / path, page, gold, question)
        lines, marks = found["lines"], found["marks"]
    from evidence.reader import available_engine

    return {
        "n": opened["n"],
        "text": text,
        "image": available_engine() == "pymupdf",
        "lines": lines,
        "marks": [r for m in marks for r in m["rects"]],
        "words": [m["text"] for m in marks],
    }


def document_rows(path: str, pages, q: str = "", base: Path | None = None) -> dict:
    """왼쪽 쪽 목록에 보일 앞 글 160자. 찾는 글자가 있으면 그 둘레를 준다. 한 번에 200쪽까지."""
    out = {}
    for p, x in _doc_texts(path, pages[:200], base).items():
        at = max(0, x.lower().find(q) - 20) if q else 0
        out[p] = re.sub(r"\s+", " ", x[at : at + 160])
    return {"rows": out}


def document_find(path: str, q: str, base: Path | None = None) -> dict:
    """글자가 있는 쪽 번호. 문서를 다 읽기 전이면 wait."""
    f = (_places().base if base is None else base) / path
    pages = _DOCS[str(f)]["pages"]
    if pages is None:
        return {"wait": True}
    return {"pages": [p["page"] for p in pages if q in p["text"].lower()]}


def add_documents(files, base: Path | None = None, bot: str = "") -> dict:
    """문서 화면의 "문서 추가": 고른 PDF를 base/data/에 복사한다. 원본은 그대로 두고, 있는 파일은 덮어쓰지 않는다.

    이름이 같은 문서가 data/ 아래 어디든 있으면 복사하지 않는다 (내용까지 같으면 same, 다르면 errors).
    data/는 레포에서 .gitignore라 커밋에 딸려 가지 않는다."""
    base = _places().base if base is None else base
    added, same, errors = [], [], []
    for f in map(Path, files):
        name = unicodedata.normalize("NFC", f.name)
        try:
            with f.open("rb") as src:
                head = src.read(1024)
            if f.suffix.lower() != ".pdf" or b"%PDF-" not in head:
                raise ValueError("PDF 파일이 아니에요")
            twins = [
                d
                for d in document_files(base)
                if not d.get("linked")
                and unicodedata.normalize("NFC", Path(d["path"]).name).casefold()
                == name.casefold()
            ]
            twin = next(
                (d for d in twins if filecmp.cmp(f, base / d["path"], shallow=False)),
                None,
            )
            if twin:
                same.append({"name": name, "path": twin["path"]})
                continue
            if twins:
                raise ValueError(
                    "이름이 같은 다른 문서가 이미 있어요. 파일 이름을 바꿔서 다시 넣어 주세요"
                )
            out = base / "data" / name
            out.parent.mkdir(parents=True, exist_ok=True)
            with f.open("rb") as src, out.open("xb") as dst:  # x: 있으면 실패
                try:
                    shutil.copyfileobj(src, dst)
                except OSError:
                    dst.close()
                    out.unlink(missing_ok=True)  # 반만 복사된 파일은 남기지 않는다
                    raise
            added.append(f"data/{name}")
        except FileExistsError:
            errors.append({"name": name, "error": "이름이 같은 파일이 이미 있어요"})
        except ValueError as e:
            errors.append({"name": name, "error": str(e)})
        except OSError as e:
            errors.append(
                {"name": name, "error": f"파일을 넣지 못했어요 ({type(e).__name__})"}
            )
    if bot and (added or same):
        try:
            _own_docs(bot, [*added, *(x["path"] for x in same)], base)
        except OSError:  # 문서는 이미 들어갔다. 봇에 못 붙이면 "안 붙은 문서"로 보인다
            pass
    return {
        "added": added,
        "same": same,
        "errors": errors,
        "documents": document_files(base),
    }


# 엑셀 첫 줄을 한국어로 적어도 되게 (왼쪽 → 질문 파일의 칸 이름)
SHEET_NAMES = {
    "번호": "id",
    "질문": "text",
    "정답": "gold_answer",
    "문서": "gold_source",
    "근거 문서": "gold_source",
    "쪽": "gold_pages",
    "근거 쪽": "gold_pages",
}
XLSX_MAX = 50_000_000  # 압축을 푼 크기. 작은 파일이 메모리를 다 먹지 않게
_X = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"


# 엑셀이 번호로만 적는 기본 서식 중 값이 달라 보이는 것 (ECMA-376 18.8.30)
_LOOKS = {
    9: "0%",
    10: "0%",
    18: "h:m",
    19: "h:m:s",
    20: "h:m",
    21: "h:m:s",
    22: "y h:m",
}
_LOOKS |= dict.fromkeys((*range(14, 18), *range(27, 37), *range(50, 59)), "y")
_LOOKS |= {45: "m:s", 46: "[h]:m:s", 47: "m:s"}


def _xlsx_looks(styles) -> dict[str, str]:
    """{칸의 s 번호: 서식}. 따옴표 · 대괄호 안의 글자는 서식 기호가 아니라서 뺀다."""
    own = {
        int(f.get("numFmtId")): re.sub(
            r'"[^"]*"|\[(?![hms]+\])[^\]]*\]|\\.', "", f.get("formatCode"), flags=re.I
        )
        for f in styles.iter(f"{_X}numFmt")
        if f.get("numFmtId") and f.get("formatCode")
    }
    used = styles.find(f"{_X}cellXfs")
    ids = [int(x.get("numFmtId") or 0) for x in used] if used is not None else []
    return {str(i): own.get(n, _LOOKS.get(n, "")) for i, n in enumerate(ids)}


def _as_shown(value: str, look: str, from_1904: bool) -> str:
    """숫자 칸을 엑셀에 보이는 뜻대로: 0.75 → 75%, 46023 → 2026-01-01, 0.30000000000000004 → 0.3."""
    try:
        n = float(value)
    except ValueError:
        return value
    look = look.lower()
    if "%" in look:
        return f"{n * 100:.10g}%"
    day, clock = re.search(r"[yd]", look), re.search(r"[hs]", look)
    if (day or clock) and 0 <= n < 2_958_466:  # 9999-12-31까지
        seconds = round(n * 86400)
        date, rest = divmod(seconds, 86400)
        first = datetime(1904, 1, 1) if from_1904 else datetime(1899, 12, 30)
        shown = f"{first + timedelta(days=date):%Y-%m-%d}"
        if day and not (clock or rest):
            return shown
        h, m, sec = rest // 3600, rest // 60 % 60, rest % 60
        if "h" not in look and clock:  # 분:초
            return f"{(seconds if '[' in look else rest % 3600) // 60}:{sec:02d}"
        if not day and "[" in look:  # [h]: 24시간이 넘어도 이어서 센 시간
            h = seconds // 3600
        at = f"{h}:{m:02d}" + (f":{sec:02d}" if "s" in look and sec else "")
        return f"{shown} {at}" if day and n >= 1 else at
    return value if re.fullmatch(r"-?\d+", value) else f"{n:.15g}"


def xlsx_to_csv(path: Path) -> bytes:
    """엑셀의 첫 시트 → CSV(UTF-8). 글자 · 숫자 · 계산된 값만 읽는다. 못 읽으면 ValueError.

    칸을 읽는 데만 쓰려고 라이브러리를 더하지 않고 파일 안의 XML을 바로 읽는다."""
    try:
        with zipfile.ZipFile(path) as z:
            if sum(i.file_size for i in z.infolist()) > XLSX_MAX:
                raise ValueError("엑셀 파일이 너무 커요")
            read = lambda n: ElementTree.fromstring(z.read(n))  # noqa: E731
            shared = []
            if "xl/sharedStrings.xml" in z.namelist():
                for si in read("xl/sharedStrings.xml").iter(f"{_X}si"):
                    # rPh는 한자 위의 읽는 소리라 뺀다
                    runs = [*si.findall(f"{_X}t"), *si.findall(f"{_X}r/{_X}t")]
                    shared.append("".join(t.text or "" for t in runs))
            looks = {}
            if "xl/styles.xml" in z.namelist():
                looks = _xlsx_looks(read("xl/styles.xml"))
            book = read("xl/workbook.xml")
            pr = book.find(f"{_X}workbookPr")
            from_1904 = pr is not None and pr.get("date1904") in ("1", "true")
            first = next(book.iter(f"{_X}sheet"))
            rid = next(v for k, v in first.attrib.items() if k.endswith("}id"))
            rels = {r.get("Id"): r.get("Target") for r in read(_RELS)}
            sheet = posixpath.normpath(posixpath.join("/xl", rels[rid])).lstrip("/")
            table = []
            for row in read(sheet).iter(f"{_X}row"):
                cells = []
                for c in row.iter(f"{_X}c"):
                    col = 0
                    for ch in re.match(r"[A-Z]*", c.get("r") or "")[0]:
                        col = col * 26 + ord(ch) - 64
                    cells += [""] * (
                        min(col, 1000) - 1 - len(cells)
                    )  # 빈 칸은 빠져 있다
                    v = c.findtext(f"{_X}v") or ""
                    if c.get("t") == "s":
                        v = shared[int(v)]
                    elif c.get("t") == "inlineStr":
                        v = "".join(t.text or "" for t in c.iter(f"{_X}t"))
                    elif c.get("t") in (None, "n") and v:
                        v = _as_shown(v, looks.get(c.get("s") or "0", ""), from_1904)
                    cells.append(v)
                table.append(cells)
    except (
        zipfile.BadZipFile,
        ElementTree.ParseError,
        KeyError,
        IndexError,
        StopIteration,
    ):
        raise ValueError("엑셀 파일을 읽지 못했어요") from None
    if table:
        table[0] = [_column(c) for c in table[0]]
    out = io.StringIO(newline="")
    csv.writer(out).writerows(table)
    return out.getvalue().encode("utf-8")


_RELS = "xl/_rels/workbook.xml.rels"


def _csv_names(raw: bytes) -> bytes:
    """CSV 첫 줄의 한국어 칸 이름(질문 · 정답 …)을 marker run이 읽는 이름으로. 바꿀 것이 없으면 그대로."""
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        try:
            text = raw.decode("cp949")
        except UnicodeDecodeError:
            return raw
    try:
        rows = list(csv.reader(io.StringIO(text, newline="")))
    except csv.Error:
        return raw  # 까닭은 _sheet_problems가 알려 준다
    new = [_column(n) for n in rows[0]] if rows else []
    if not rows or new == rows[0]:
        return raw
    out = io.StringIO(newline="")
    csv.writer(out).writerows([new, *rows[1:]])
    return out.getvalue().encode("utf-8")


def _column(name: str) -> str:
    """ "정답 (필수)"처럼 설명을 붙였거나 칸 안에서 줄을 바꿔도 알아본다. 모르는 이름은 그대로."""
    plain = " ".join(re.sub(r"\([^)]*\)", " ", name).split())
    return SHEET_NAMES.get(plain, name)


def _add_sheet(f: Path, base: Path) -> dict:
    """테스트 케이스 파일을 넣는다. 엑셀은 CSV로 바꿔서 (marker run이 CSV를 읽는다)."""
    if f.suffix.lower() != ".xlsx":
        return add_questions(f, base, rename=True)
    try:
        raw = xlsx_to_csv(f)
    except (ValueError, OSError) as e:
        why = e if isinstance(e, ValueError) else "파일을 열지 못했어요"
        return {"ok": False, "error": f"{f.name}: {why}"}
    with tempfile.TemporaryDirectory() as tmp:
        made = Path(tmp) / f"{f.stem}.csv"
        made.write_bytes(raw)
        return add_questions(made, base, rename=True)


def take_files(files, base: Path | None = None) -> dict:
    """새 평가 화면에 넣은 파일들: PDF는 문서로, 엑셀 · CSV · JSONL은 테스트 케이스 파일로 넣는다.

    이름이 같은 다른 테스트 케이스 파일이 있으면 덮어쓰지 않고 새 이름(-2)으로 넣는다."""
    base = _places().base if base is None else base
    files = [Path(f) for f in files]
    pdfs = [f for f in files if f.suffix.lower() == ".pdf"]
    sheets = [f for f in files if f.suffix.lower() in (".csv", ".jsonl", ".xlsx")]
    out, errors = {"docs": [], "set": None}, []
    if len(pdfs) + len(sheets) < len(files):
        errors.append("PDF와 테스트 케이스 파일(엑셀 · CSV · JSONL)만 넣을 수 있어요.")
    if pdfs:
        got = add_documents(pdfs, base)
        out["docs"] = [*got["added"], *(x["path"] for x in got["same"])]
        errors += [f"{x['name']}: {x['error']}." for x in got["errors"]]
    if len(sheets) > 1:
        errors.append("테스트 케이스 파일은 한 번에 하나만 쓸 수 있어요.")
    elif sheets:
        got = _add_sheet(sheets[0], base)
        if got["ok"]:
            out["set"] = got["path"]
        else:
            errors.append(" · ".join([got["error"], *got.get("lines", [])]) + ".")
    return {
        **out,
        "errors": errors,
        "documents": document_files(base),
        "sets": question_sets(base),
    }


def find_question(text: str, base: Path | None = None) -> tuple[dict, str] | None:
    """직접 묻기: 시험지(data/ 질문 파일)에 글자가 똑같은 질문이 있으면 (문항, 파일 경로)."""
    want = " ".join(text.split())
    for qs in question_sets(base):
        for r in qs["rows"]:
            if " ".join(str(r.get("text") or "").split()) == want:
                return r, qs["path"]
    return None


def ask_once(
    opts: dict, *, bots_dir=None, base: Path | None = None, env=None, asker=None
) -> dict:
    """직접 묻기 (#249): 질문 하나를 고른 봇에 보내고 답을 돌려준다.

    시험지에 같은 질문이 있으면 그 정답으로 규칙(m0) 채점까지 한다. 없으면 정답이 없어서 채점은 안 한다.
    키는 쓰지 않는다 (LLM 채점 없음). 봇 오류 문구는 connect.http_bot이 키 · 주소를 가린 그대로.
    """
    from connect.http_bot import BotError, BotGaveUpError, ask
    from connect.run_ask import load_bot
    from judge.rule import judge

    base = _places().base if base is None else base
    env = os.environ if env is None else env
    text = " ".join(str(opts.get("question") or "").split())
    if not text:
        return {"ok": False, "error": "질문을 적어 주세요"}
    bots = bot_options(bots_dir, base)
    try:
        b = _picked_bot(bots, opts)
    except ValueError as e:
        return {"ok": False, "error": str(e)}
    try:
        bot = load_bot(Path(b["full"]))
        r = (asker or ask)(bot, text, env=env)
    except (BotError, ValueError) as e:
        why = str(e)
        if isinstance(e, BotGaveUpError) and "timed out" in why:
            easy = "봇이 시간 안에 답하지 않았어요. 잠시 뒤에 다시 물어봐 주세요."
        elif isinstance(e, BotGaveUpError) and (
            "URLError" in why or "ConnectionRefused" in why
        ):
            easy = (
                "봇에 연결할 수 없어요. 봇이 켜져 있는지, 주소가 맞는지 확인해 주세요."
            )
        else:
            return {"ok": False, "error": f"봇이 답하지 못했어요: {why}"}
        return {"ok": False, "error": easy, "detail": why}
    sources = [
        {
            "source": x.get("source"),
            "page": x.get("page"),
            "text": (x.get("text") or "")[:600],
        }
        for x in (r.get("sources") or [])
        if isinstance(x, dict)
    ]
    out = {
        "ok": True,
        "question": text,
        "bot": f"{bot['name']} · {bot['version']}",
        "answer": r.get("answer") or "",
        "sources": sources,
        "latencyMs": r.get("latency_ms"),
        "verdict": None,
        "reason": "시험지에 없는 질문이라 정답이 없어서 채점하지 않았어요. "
        "문서 근거로 채점하는 기능은 준비 중이에요.",
    }
    found = find_question(text, base)
    if found:
        q, path = found
        v = judge(
            {
                "id": q["id"],
                "version": bot["version"],
                "question": text,
                "answer": out["answer"],
                "sources": r.get("sources") or [],
                # 함정의 정답 칸 글은 이유라 채점에는 안 쓴다 (#315). 화면에는 아래 gold로 보인다
                "gold_answer": "" if q.get("type") == "trap" else q["gold"],
                "gold_source": q["source"],
                "gold_pages": q["pages"],
            },
            q.get("type") or "short",
        )
        out.update(
            verdict=v.get("verdict"),
            reason=v.get("reason") or "",
            questionId=q["id"],
            setPath=path,
            type=q.get("type"),
            gold=q["gold"],
            goldSource=q["source"],
            goldPages=q["pages"],
        )
    return out


def build(
    verdict_files: list[Path],
    answers_file: Path | list[Path] | None = None,
    labels_file: Path | None = None,
    env=None,
) -> dict:
    """answers_file은 여러 개여도 된다 (결과 폴더마다 하나, marker ui). 결과 폴더는 자기 답, 그 밖은 (질문, 봇, 버전)으로 짝짓는다."""
    env = os.environ if env is None else env
    answer_files = answers_file if isinstance(answers_file, list) else [answers_file]
    answer_files = [f for f in answer_files if f]
    answers = {_key(a): a for f in answer_files for a in read_jsonl(f)}
    labels = load_labels(labels_file) if labels_file else None
    # 같은 봇에 같은 질문을 여러 번 돌리면 키가 겹친다. 결과 폴더는 자기 답 파일만 쓴다
    given = {Path(f).resolve() for f in answer_files}

    def read(p: Path) -> dict:
        own = p.with_name("answers.jsonl")
        mine = in_run_folder(p) and own.resolve() in given
        found = {_key(a): a for a in read_jsonl(own)} if mine else answers
        return build_run(p, found, labels, guess_version(p), mine)

    runs = [read(p) for p in verdict_files]
    return {
        "runs": runs,
        "answersFile": ", ".join(dict.fromkeys(f.name for f in answer_files)) or None,
        "labelsFile": labels_file.name if labels_file else None,
        "labelRows": len(labels) if labels else 0,
        "keys": {name: bool(env.get(name)) for name in KEY_ENV},  # 값은 넣지 않음
        "setup": setup_options(),
        "questionSets": question_sets(),
        "documents": document_files(),
        "look": load_look(),
        "about": about(),
    }


def render(data: dict, template: Path = TEMPLATE) -> str:
    html = template.read_text(encoding="utf-8")
    blob = json.dumps(data, ensure_ascii=False)
    # "<"를 하나도 안 남긴다. 답에 "<!--"와 "<script"가 함께 있으면 브라우저가 뒤의 화면 코드까지 글로 읽는다
    blob = blob.replace("<", "\\u003c")
    return html.replace(PLACEHOLDER, blob)


CHANGED = "테스트 케이스 파일이 바뀌어서 새로 읽었어요. 다시 확인하고 실행해 주세요"
ASKED = ".asked"  # data/runs/.asked: 검토에서 빼거나 고친 테스트 케이스를 적어 두는 곳


def picked_rows(rows: list[dict], cut=None, edits=None) -> list[dict]:
    """테스트 케이스 검토에서 고른 줄. cut: 뺄 줄 번호들, edits: {줄 번호: {text, gold}}. 틀리면 ValueError."""
    cut = {int(i) for i in cut or []}
    edits = {int(i): e for i, e in (edits or {}).items()}
    out = []
    for i, row in enumerate(rows):
        if i in cut:
            continue
        row, e = dict(row), edits.get(i, {})
        new = {k: str(e[k]).strip() for k in ("text", "gold") if k in e}
        if not all(new.values()):
            raise ValueError(f"{i + 1}번째 테스트 케이스의 질문과 정답을 채워 주세요")
        if isinstance(row.get("gold_answer"), (int, float)):  # 채점기는 글만 읽는다
            row["gold_answer"] = str(row["gold_answer"])
        if isinstance(row.get("gold_pages"), int):  # 채점기는 목록만 읽는다
            row["gold_pages"] = _pages(row["gold_pages"])
        if "text" in new:
            row["text" if row.get("text") else "question"] = new["text"]
        if "gold" in new:
            row["gold_answer"] = new["gold"]
            row.pop("goldFacts", None)  # 고치기 전 정답을 나눈 것이라 이제 안 맞는다
        out.append(row)
    if rows and not out:
        raise ValueError("테스트 케이스를 하나 이상 골라 주세요")
    return out


STOP_SAYS = "중간에 멈췄어요: "  # pipeline.run이 멈춘 까닭을 알리는 줄


def _end_of(lines: list[str], out_dir: Path, total: int) -> dict:
    why = next((x.split(STOP_SAYS, 1)[1] for x in lines if STOP_SAYS in x), None)
    asked = len(_read_whole_lines(out_dir / "answers.jsonl"))
    return {"why": why, "left": max(0, total - asked)}


class CheckRunner:
    """새 검사 화면의 "검사 시작" (#237): marker run(pipeline.run)을 따로 띄우고 진행 줄을 모은다.

    셸을 거치지 않고 인자 목록으로만 부른다. 봇은 봇 목록에 있는 파일만 받는다.
    채점기는 화면이 보내지 않고 늘 marker run의 기본값이다 (#355). judge는 테스트에서 규칙 채점을 돌릴 때만 넘긴다.
    """

    def __init__(self, bots_dir=None, runs_dir: Path | None = None, here=None):
        self.here = here or _places()
        self.bots_dir = bots_dir
        self.runs_dir = runs_dir or self.here.runs_dir
        self.proc = None
        self.stopped = None  # 사람이 멈춘 평가. 스스로 멈춘 것과 까닭을 가른다
        self.reader: threading.Thread | None = None
        self.lines: list[str] = []
        self.out_dir: Path | None = None
        self.meta: dict = {}  # 실시간 화면 머리말: 봇 · 질문 파일 · 채점기 · 문항 수
        self.asking: list[dict] = []  # 물을 질문 순서 (지금 묻는 질문을 보여 주려고)
        self.began: float | None = None  # 시작 · 끝 (time.monotonic)
        self.ended: float | None = None
        self.last_answer: tuple[int, float] = (0, 0.0)  # 받은 답 수, 그때 시각

    def command(self, opts: dict) -> tuple[list[str], Path]:
        """화면에서 고른 값 → (실행할 명령, 결과 폴더). 값이 이상하면 ValueError(화면에 보일 문구)."""
        from pipeline.run import DEFAULT_JUDGE, JUDGES, LLM_JUDGES, default_out_dir

        bots = bot_options(self.bots_dir, self.here.base)
        bot = _picked_bot(bots, opts)
        q = str(opts.get("questions") or "").strip()
        if not q:
            raise ValueError("질문 파일을 적어 주세요")
        questions = Path(q)
        if not questions.is_absolute():
            questions = (
                self.here.base / questions
            )  # 레포면 레포 맨 위, 설치본이면 지금 폴더 기준
        if not questions.is_file():
            raise ValueError(f"질문 파일이 없어요: {q}")
        judge = opts.get("judge") or DEFAULT_JUDGE
        if judge not in JUDGES:
            raise ValueError(f"모르는 채점 방식이에요: {judge}")
        clarify = opts.get("clarify") is True
        if (judge in LLM_JUDGES or clarify) and not os.environ.get("OPENAI_API_KEY"):
            raise ValueError(
                "OpenAI 키를 먼저 넣어 주세요 (옵션 → 모델 → API 키). 채점에 필요해요"
            )
        try:
            rows = _read_rows(questions)
        except (OSError, ValueError) as e:
            raise ValueError(f"질문 파일을 읽지 못했어요: {e}") from None
        if opts.get("mark") and opts["mark"] != _file_mark(questions):
            raise ValueError(CHANGED)
        picked = picked_rows(rows, opts.get("cut"), opts.get("edits"))
        bot_file = Path(bot["full"])
        out_dir = default_out_dir(bot, datetime.now())
        if self.runs_dir != out_dir.parent:
            out_dir = self.runs_dir / out_dir.name
        if (
            picked != rows
        ):  # 검토에서 빼거나 고쳤다: 원래 파일은 두고 이번에 물을 것만 따로 적는다
            rows = picked
            questions = self.runs_dir / ASKED / out_dir.name / f"{questions.stem}.jsonl"
            questions.parent.mkdir(parents=True, exist_ok=True)
            questions.write_text(
                "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows),
                encoding="utf-8",
            )
        cmd = [
            sys.executable,
            "-m",
            "marker_cli",  # marker run과 같은 길: 설치본이면 .env · 결과 폴더를 지금 폴더 기준으로
            "run",
            "--bot",
            str(bot_file),
            "--questions",
            str(questions),
            "--judge",
            judge,
            "--out-dir",
            str(out_dir),
        ]
        limit = str(opts.get("limit") or "").strip()
        if limit:
            if not limit.isdigit() or int(limit) < 1:
                raise ValueError("앞에서 몇 개만은 1 이상의 숫자예요")
            cmd += ["--limit", limit]
        if clarify:
            cmd.append("--clarify")
        self.asking = [
            {"id": r.get("id"), "question": r.get("text") or r.get("question") or ""}
            for r in rows
        ][: int(limit) if limit else None]
        self.meta = {
            "bot": f"{bot['name']} · {bot['version']}",
            "questions": q,
            "judge": judge,
            "total": len(self.asking),
        }
        return cmd, out_dir

    def start(self, opts: dict) -> dict:
        if self.proc and self.proc.poll() is None:
            return {"ok": False, "error": "이미 검사가 돌고 있어요"}
        try:
            cmd, out_dir = self.command(opts)
        except ValueError as e:
            return {"ok": False, "error": str(e)}
        self.lines, self.out_dir = [], out_dir
        started, self.began, self.ended = datetime.now(), time.monotonic(), None
        self.last_answer = (0, self.began)
        env = {**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONUNBUFFERED": "1"}
        self.proc = subprocess.Popen(
            cmd,
            cwd=self.here.base,
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        self.reader = threading.Thread(
            target=self._read, args=(self.proc, out_dir, started), daemon=True
        )
        self.reader.start()
        return {"ok": True, "outDir": out_dir.name}

    def _read(self, proc, out_dir: Path, started: datetime):
        began, lines = self.began, self.lines
        question_set = Path(self.meta.get("questions") or "").stem or None
        total = self.meta.get("total") or 0
        for line in proc.stdout:
            if line.strip():
                lines.append(line.rstrip())
        proc.wait()
        stopped = proc is self.stopped
        ended = time.monotonic()
        if proc is self.proc:
            self.ended = ended
        if out_dir.is_dir():  # 걸린 시간을 결과 폴더에 남긴다 (결과 화면이 읽음)
            with contextlib.suppress(OSError):
                times = {
                    **times_of(out_dir, started, ended - began),
                    "questionSet": question_set,
                    "end": None if stopped else _end_of(lines, out_dir, total),
                }
                (out_dir / TIMES_FILE).write_text(
                    json.dumps(times, ensure_ascii=False, indent=2),
                    encoding="utf-8",
                )

    def status(self) -> dict:
        code = None if self.proc is None else self.proc.poll()
        # 걸린 시간까지 적은 뒤에 끝난 걸로 본다 (바로 결과를 다시 읽으니까)
        if code is not None and self.reader is not None:
            self.reader.join(2)
        done = self.proc is not None and code is not None
        found = self.progress()
        # 판정이 한 줄도 없으면 보여 줄 결과가 없다. 정답 없는 질문뿐이라 채점할 것이 없던 평가는 결과로 연다
        report = found["judged"] or (
            code == 0 and found["asked"] and (self.out_dir / "verdicts.jsonl").is_file()
        )
        return {
            "running": self.proc is not None and code is None,
            "done": done,
            "code": code,
            "lines": self.lines[-8:],
            "outDir": self.out_dir.name if self.out_dir else None,
            "hasResult": bool(done and report),
            **found,
        }

    def stop(self) -> dict:
        """실시간 화면의 "멈추기": marker run을 끝낸다. 받은 답 · 판정은 폴더에 남는다."""
        if not (self.proc and self.proc.poll() is None):
            return {"ok": False, "error": "돌고 있는 검사가 없어요"}
        self.stopped = self.proc
        self.proc.terminate()
        self.lines.append("멈췄어요 (화면에서 멈추기)")
        return {"ok": True}

    def progress(self) -> dict:
        """실시간 화면 (#247): 받은 답마다 한 줄(질문 · 봇 답 · 판정). 판정이 아직이면 verdict가 None.

        쓰는 중인 줄은 건너뛴다. current는 지금 봇에 묻는 질문 (안 돌거나 다 물었으면 None).
        """
        out = {"meta": self.meta, "asked": 0, "judged": 0, "items": [], "current": None}
        now = time.monotonic()
        if self.began is not None:
            out["elapsed"] = round((self.ended or now) - self.began, 1)
        if not self.out_dir:
            return out
        answers = _read_whole_lines(self.out_dir / "answers.jsonl")
        verdicts = {
            _key(v): v for v in _read_whole_lines(self.out_dir / "verdicts.jsonl")
        }
        out["asked"], out["judged"] = len(answers), len(verdicts)
        for a in answers:
            v = verdicts.get(_key(a))
            row = item(v or {"questionId": a.get("questionId", a.get("id"))}, a, None)
            row.pop("sources")  # 1초마다 보내니 가볍게. 근거는 결과 화면에서
            out["items"].append(
                {
                    **row,
                    "judged": v is not None,
                    "noGold": _no_gold(a),
                }
            )
        if self.proc and self.proc.poll() is None and len(answers) < len(self.asking):
            out["current"] = self.asking[len(answers)]
            if self.last_answer[0] != len(answers):
                self.last_answer = (len(answers), now)
            out["currentSeconds"] = round(now - self.last_answer[1], 1)
        return out


def _read_rows(path: Path) -> list[dict]:
    """질문 파일의 줄. 깨진 줄은 건너뛴다 (marker run이 알아서 알려 줌)."""
    if path.suffix.lower() == ".csv":
        from connect.run_ask import load_questions

        return load_questions(path)
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            r = json.loads(line) if line.strip() else None
        except ValueError:
            continue
        if isinstance(r, dict):
            rows.append(r)
    return rows


def _read_whole_lines(path: Path) -> list[dict]:
    """다른 프로세스가 쓰는 중인 jsonl: 끝까지 쓴 줄만 읽는다 (마지막 줄이 반쯤이면 버림)."""
    if not path.is_file():
        return []
    rows = []
    with open(path, encoding="utf-8") as fp:
        for line in fp:
            if not line.endswith("\n"):
                break
            try:
                rows.append(json.loads(line))
            except ValueError:
                continue
    return rows


def _sheet_problems(name: str, raw: bytes) -> list[str]:
    """시험지로 쓸 수 없는 까닭을 줄마다 쉬운 말로. 비어 있으면 써도 된다."""
    csv_file = name.lower().endswith(".csv")
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        try:
            if not csv_file:
                raise
            text = raw.decode("cp949")  # 한국어 엑셀의 "CSV(쉼표로 분리)"
        except UnicodeDecodeError:
            return ["글자를 읽을 수 없어요. 파일을 UTF-8로 다시 저장해 주세요"]
    bad, rows = [], []  # rows: (줄 번호, 내용)
    if csv_file:
        reader = csv.DictReader(io.StringIO(text, newline=""))
        try:
            names = [(n or "").strip() for n in reader.fieldnames or []]
            if not {"text", "question"} & set(names):
                return ["1번째 줄: 칸 이름에 질문이 없어요 (예: 질문,정답)"]
            reader.fieldnames = names
            for r in reader:
                r = {k: v.strip() for k, v in r.items() if k and isinstance(v, str)}
                if any(r.values()):
                    rows.append((reader.line_num, r))
        except csv.Error:
            return [f"{reader.line_num}번째 줄: 표로 읽을 수 없어요"]
    else:
        for i, line in enumerate(text.splitlines(), 1):
            if not line.strip():
                continue
            try:
                r = json.loads(line)
            except ValueError:
                bad.append(f"{i}번째 줄: 따옴표나 쉼표, 괄호가 빠졌어요")
                continue
            if not isinstance(r, dict):
                bad.append(f"{i}번째 줄: {{ }}로 감싼 한 줄이어야 해요")
            elif r.get("id") in (None, ""):
                bad.append(f'{i}번째 줄: 번호가 없어요 (예: "id": "q1")')
            else:
                rows.append((i, r))
    seen = {}
    for i, r in rows:
        q, key = r.get("text") or r.get("question"), str(r.get("id") or "")
        if not (isinstance(q, str) and q.strip()):
            bad.append(f"{i}번째 줄: 질문(text)이 없어요")
        elif key and key in seen:
            bad.append(f"{i}번째 줄: 번호 {key[:40]}가 {seen[key]}번째 줄과 같아요")
        if csv_file and re.match(r"\d{4}-\d{2}-\d{2}", r.get("gold_pages") or ""):
            bad.append(
                f"{i}번째 줄: 쪽이 날짜로 바뀌어 있어요. 엑셀에서 쪽 칸을 '텍스트'로 바꾸고 다시 적어 주세요"
            )
        if key:
            seen.setdefault(key, i)
    if not rows and not bad:
        bad.append("질문이 하나도 없어요")
    return bad


def add_questions(path: Path, base: Path, rename: bool = False) -> dict:
    """ "시험지 추가": 고른 JSONL · CSV를 base/data/questions/에 복사하고 목록 맨 위에 올린다.

    이미 data/ 안에 있는 파일은 복사하지 않고 고르기만 한다. 이름이 같은 다른 시험지가 있으면 덮어쓰지 않고
    clash로 새 이름을 알려 준다. 그 이름으로 넣으려면 rename=True로 다시 부른다."""
    name = unicodedata.normalize("NFC", path.name)
    if path.suffix.lower() not in (".jsonl", ".csv"):
        return {"ok": False, "error": f"{name}: JSONL이나 CSV 파일만 넣을 수 있어요"}
    try:
        raw = path.read_bytes()
        if path.suffix.lower() == ".csv":
            raw = _csv_names(raw)
        if bad := _sheet_problems(name, raw):
            more = [f"이런 줄이 {len(bad) - 3}개 더 있어요"] if len(bad) > 3 else []
            return {
                "ok": False,
                "error": f"{name}은 넣지 못했어요",
                "lines": bad[:3] + more,
            }
        if path.suffix.lower() == ".jsonl":
            raw = raw.removeprefix(
                b"\xef\xbb\xbf"
            )  # 메모장이 붙이는 표시. 검사는 못 읽는다
        files = _question_files(base)
        stem = lambda f: unicodedata.normalize("NFC", Path(f).stem).casefold()  # noqa: E731
        twins = [f for f in files if stem(f) == stem(name)]
        here = next((f for f in files if f.resolve() == path.resolve()), None)
        out = here or next((f for f in twins if f.read_bytes() == raw), None)
        same = out is not None
        if not same:
            folder, n = base / "data" / "questions", 2
            used = {stem(f) for f in [*files, *folder.glob("*")]}
            if stem(name) in used:
                while stem(new := f"{Path(name).stem}-{n}{path.suffix}") in used:
                    n += 1
                if not rename:
                    clash = {"name": Path(name).stem, "as": Path(new).stem}
                    return {"ok": False, "clash": clash}
                name = new
            folder.mkdir(parents=True, exist_ok=True)
            out = folder / name
            with out.open("xb") as f:  # x: 있으면 실패
                f.write(raw)
    except OSError as e:
        return {"ok": False, "error": f"{name}을 넣지 못했어요 ({type(e).__name__})"}
    shown = out.relative_to(base).as_posix()
    mark_questions(shown, base)
    return {"ok": True, "path": shown, "same": same, "sets": question_sets(base)}


def _next_ids(ids: list[str], n: int) -> list[str]:
    """이어 붙일 문항 번호. 마지막 문항의 모양을 따른다: T-PUB-W1-09 → T-PUB-W1-10, 숫자로 안 끝나면 q1부터."""
    m = re.fullmatch(r"(.*?)(\d+)", ids[-1]) if ids else None
    head, width = (m[1], len(m[2])) if m else ("q", 1)
    used = [re.fullmatch(re.escape(head) + r"(\d+)", i) for i in ids]
    top = max((int(u[1]) for u in used if u), default=0)
    return [f"{head}{top + k:0{width}d}" for k in range(1, n + 1)]


def _written_rows(rows, base: Path) -> list[dict]:
    """화면에서 적은 질문을 시험지 한 줄 모양으로 (docs/data-format.md "시험지 칸"). 틀리면 ValueError."""
    docs = {Path(d["path"]).name for d in document_files(base)}
    out, seen = [], set()
    for i, r in enumerate(rows if isinstance(rows, list) else [], 1):
        r = r if isinstance(r, dict) else {}
        text, gold, source = (
            str(r.get(k) or "").strip() for k in ("text", "gold", "source")
        )
        pages = r.get("pages") or []
        if not text or not gold:
            raise ValueError(f"{i}번째: 질문과 정답을 모두 적어 주세요")
        if max(len(text), len(gold)) > 2000:
            raise ValueError(f"{i}번째: 질문과 정답은 2,000자까지 적을 수 있어요")
        if text in seen:
            raise ValueError(f"{i}번째: 같은 질문이 두 번 있어요")
        if source and source not in docs:
            raise ValueError(f"{i}번째: 문서 목록에 없는 문서예요")
        if not all(type(p) is int and 0 < p < 100000 for p in pages) or (
            pages and not source
        ):
            raise ValueError(f"{i}번째: 근거 문서와 쪽을 확인해 주세요")
        seen.add(text)
        out.append(
            {
                "text": text,
                "gold_answer": gold,
                "gold_source": source or None,
                "gold_pages": pages,
                "sourceChunkId": None,
            }
        )
    if not out:
        raise ValueError("질문을 하나 이상 적어 주세요")
    return out


def write_questions(path: str, name: str, rows, base: Path) -> dict:
    """ "질문 직접 쓰기": path가 있으면 그 시험지 뒤에 더하고, 없으면 data/questions/이름.jsonl을 새로 만든다.

    봇도 LLM도 부르지 않는다. 있는 시험지는 원래 줄을 한 글자도 안 바꾸고 뒤에만 붙이며,
    고치기 전 파일을 data/questions/.backup/에 남긴다."""
    folder = base / "data" / "questions"
    try:
        new = _written_rows(rows, base)
        files = _question_files(base)
        if path:
            f = next((f for f in files if f.relative_to(base).as_posix() == path), None)
            if f is None or f.suffix.lower() != ".jsonl":
                raise ValueError(
                    "이 시험지에는 더할 수 없어요. 새 시험지로 저장해 주세요"
                )
            raw = f.read_bytes()
            if _sheet_problems(f.name, raw) or raw.startswith(b"\xef\xbb\xbf"):
                raise ValueError(
                    "이 시험지에 형식이 틀린 줄이 있어요. 새 시험지로 저장해 주세요"
                )
            old = [json.loads(x) for x in raw.decode("utf-8").splitlines() if x.strip()]
            texts = {str(r.get("text") or r.get("question")).strip() for r in old}
            if twin := next((r["text"] for r in new if r["text"] in texts), None):
                raise ValueError(f"이 시험지에 같은 질문이 있어요: {twin[:60]}")
            ids = _next_ids([str(r["id"]) for r in old], len(new))
        else:
            name = unicodedata.normalize("NFC", str(name or "")).strip()
            if not name or len(name) > 60:
                raise ValueError("새 시험지 이름을 60자 안으로 적어 주세요")
            if (
                re.search(r'[<>:"/\\|?*\x00-\x1f]', name)
                or name[0] == "."
                or (
                    name[-1] == "."
                    or re.fullmatch(r"(?i)(con|prn|aux|nul|com\d|lpt\d)(\..*)?", name)
                )
            ):
                raise ValueError("이름에 쓸 수 없는 글자가 있어요 (예: / : ? *)")
            f, raw, ids = folder / f"{name}.jsonl", b"", _next_ids([], len(new))
            used = {x.stem.casefold() for x in [*files, *folder.glob("*.*")]}
            if f.stem.casefold() in used:
                raise ValueError("같은 이름의 시험지가 있어요. 다른 이름을 적어 주세요")
        lines = [
            json.dumps({"id": i, **r}, ensure_ascii=False)
            for i, r in zip(ids, new, strict=True)
        ]
        glue = b"\n" if raw and not raw.endswith(b"\n") else b""
        f.parent.mkdir(parents=True, exist_ok=True)
        if raw:
            keep = (
                folder / ".backup" / f"{f.stem}-{datetime.now():%Y%m%d-%H%M%S-%f}.bak"
            )
            keep.parent.mkdir(parents=True, exist_ok=True)
            keep.write_bytes(raw)
        tmp = f.with_name(f.name + ".tmp")  # 다 쓴 다음 바꿔서 반만 적힌 파일이 안 남게
        tmp.write_bytes(raw + glue + ("\n".join(lines) + "\n").encode("utf-8"))
        tmp.replace(f)
    except ValueError as e:
        return {"ok": False, "error": str(e)}
    except OSError as e:
        return {"ok": False, "error": f"저장하지 못했어요 ({type(e).__name__})"}
    shown = f.relative_to(base).as_posix()
    mark_questions(shown, base)
    return {"ok": True, "path": shown, "sets": question_sets(base)}


# data/runs/.trash: 지운 검사를 옮겨 두는 곳. 목록은 이 폴더를 안 읽는다
TRASH = ".trash"


def trash_run(verdicts: Path) -> Path:
    """검사 결과 폴더를 지우지 않고 옆의 .trash로 옮긴다.

    marker run이 만든 runs/이름/ 폴더만 받는다 (다른 곳은 남의 파일이 섞여 있을 수 있다).
    """
    folder = verdicts.resolve().parent
    if not in_run_folder(verdicts) or folder.parent.name != "runs":
        raise ValueError(
            f"{run_name(verdicts)}: data/runs 밖에서 연 결과라 여기서 지울 수 없어요"
        )
    trash = folder.parent / TRASH
    trash.mkdir(exist_ok=True)
    to, n = trash / folder.name, 2
    while to.exists():
        to, n = trash / f"{folder.name}-{n}", n + 1
    folder.rename(to)
    return to


OPENAI_KEY = re.compile(r"sk-[A-Za-z0-9_\-]{16,390}")


def save_key(value, env_file: Path) -> dict:
    """옵션 창의 "API 키": .env의 OPENAI_API_KEY 줄만 바꾸고 이 창에도 바로 쓴다 (#355).

    다른 줄은 그대로 둔다. 키 값은 돌려주는 값 · 오류 문구에 넣지 않는다.
    """
    key = str(value or "").strip()
    if not OPENAI_KEY.fullmatch(key):
        return {"ok": False, "error": "OpenAI 키 모양이 아니에요. sk-로 시작해요"}
    env_file = env_file.resolve()  # 바로가기(링크)면 진짜 파일을 고친다
    tmp = None
    try:
        old = env_file.read_bytes().decode("utf-8-sig") if env_file.is_file() else ""
        end = "\r\n" if "\r\n" in old else "\n"
        line, rows, done = f"OPENAI_API_KEY={key}", [], False
        for row in old.splitlines():
            if re.match(r"\s*(export\s+)?OPENAI_API_KEY\s*=", row):
                if done:
                    continue  # 같은 이름이 또 있으면 뒤의 것이 이겨서, 하나만 남긴다
                row, done = line, True
            rows.append(row)
        if not done:
            rows.append(line)
        # 임시 파일에 다 쓴 뒤 바꿔 끼운다. 중간에 꺼져도 원래 .env가 남는다
        fd, tmp = tempfile.mkstemp(prefix=".env.", dir=env_file.parent)
        with os.fdopen(fd, "wb") as f:
            f.write((end.join(rows) + end).encode("utf-8"))
        os.replace(tmp, env_file)
        tmp = None
    except (OSError, UnicodeDecodeError):
        return {"ok": False, "error": ".env 파일에 저장하지 못했어요"}
    finally:
        if tmp:
            Path(tmp).unlink(missing_ok=True)
    os.environ["OPENAI_API_KEY"] = key
    return {"ok": True}


class WindowApi:
    """화면의 제목줄 버튼 · 새 검사가 부르는 것 (pywebview js_api). 밑줄로 시작하는 이름은 화면에 안 열림."""

    _window = None
    _maximized = False
    _runner: CheckRunner | None = None
    _demo = None  # 이 창이 켠 연습봇
    _sheet: Path | None = None  # 시험지 추가에서 방금 고른 파일
    _sources: dict | None = (
        None  # 지금 창이 읽은 판정 · 답 · 라벨 파일 (새 결과를 더해 다시 읽을 때)
    )

    def start_check(self, opts):
        opts = opts or {}
        self._wake_demo(opts.get("full"))
        result, base = self._runner.start(opts), self._runner.here.base
        if result.get("ok"):  # 방금 쓴 시험지도 목록 맨 위로
            mark_questions(str(opts.get("questions") or "").strip(), base)
        if result.get("ok") or result.get("error") == CHANGED:
            result = {**result, "sets": question_sets(base)}
        return self._used(opts, result)

    def _used(self, opts, result):
        """검사나 직접 묻기에 쓴 봇을 목록 맨 위로 올리고, 새 목록을 결과에 붙인다."""
        r, full = self._runner, (opts or {}).get("full")
        if result.get("ok") and full:
            mark_used(full, r.here.base)
            result = {**result, "bots": bot_options(r.bots_dir, r.here.base)}
        return result

    def check_status(self):
        return self._runner.status()

    def stop_check(self):
        return self._runner.stop()

    def add_questions(self, rename=False):
        """ "시험지 추가": 파일을 골라 목록에 넣는다. 취소하면 None. rename: 방금 고른 파일을 새 이름으로."""
        import webview

        if not rename:
            got = self._window.create_file_dialog(
                webview.FileDialog.OPEN,
                file_types=("시험지 파일 (*.jsonl;*.csv)",),
            )
            self._sheet = Path(got[0]) if got else None
        if self._sheet is None:
            return None
        return add_questions(self._sheet, self._runner.here.base, bool(rename))

    def write_questions(self, path, name, rows):
        return write_questions(path, name, rows, self._runner.here.base)

    def save_compare(self, data):
        """비교 화면의 "파일로 저장": 어디에 둘지 묻고 compare.html을 쓴다. 취소하면 None."""
        import webview

        from ui.compare_file import render_compare

        try:
            html = render_compare(data)
        except (KeyError, TypeError, ValueError) as e:
            return {"ok": False, "error": f"비교를 저장하지 못했어요: {e}"}
        runs = self._runner.runs_dir
        got = self._window.create_file_dialog(
            webview.FileDialog.SAVE,
            directory=str(runs if runs.is_dir() else self._runner.here.base),
            save_filename="compare.html",
            file_types=("웹 문서 (*.html)",),
        )
        if not got:
            return None
        path = Path(got if isinstance(got, str) else got[0])
        try:
            path.write_text(html, encoding="utf-8")
        except OSError as e:
            return {"ok": False, "error": f"비교를 저장하지 못했어요: {e}"}
        return {"ok": True, "path": str(path)}

    def save_look(self, look):
        return save_look(look)

    def save_key(self, value):
        return save_key(value, self._runner.here.env_file)

    def save_profile(self, full, profile):
        r = self._runner
        return save_profile(str(full), profile, r.bots_dir, r.here.base)

    def add_bot(self, form):
        r = self._runner
        return add_bot(form, r.bots_dir, r.here.base)

    def remove_bot(self, full):
        r = self._runner
        return remove_bot(str(full), r.bots_dir, r.here.base)

    def check_bot(self, form):
        return check_bot(form)

    def save_note(self, bot, text):
        return save_note(bot, text, self._runner.here.base)

    def save_timeout(self, full, seconds):
        r = self._runner
        return save_timeout(str(full), seconds, r.bots_dir, r.here.base)

    def read_document(self, path):
        return read_document(str(path))

    def document_text(self, path, page):
        return document_text(str(path), int(page))

    def document_rows(self, path, pages, q):
        return document_rows(str(path), [int(p) for p in pages], str(q))

    def document_find(self, path, q):
        return document_find(str(path), str(q))

    def add_documents(self, bot=""):
        """문서 화면의 "문서 추가": PDF를 여러 개 고를 수 있다. 취소하면 None."""
        import webview

        got = self._window.create_file_dialog(
            webview.FileDialog.OPEN,
            allow_multiple=True,
            file_types=("PDF 파일 (*.pdf)",),
        )
        return add_documents(got, self._runner.here.base, str(bot)) if got else None

    def pick_files(self):
        """새 평가의 "PDF 고르기". 여러 개를 고를 수 있다. 취소하면 None."""
        import webview

        got = self._window.create_file_dialog(
            webview.FileDialog.OPEN,
            allow_multiple=True,
            file_types=(
                "PDF · 테스트 케이스 (*.pdf;*.xlsx;*.csv;*.jsonl)",
                "PDF 파일 (*.pdf)",
                "테스트 케이스 파일 (*.xlsx;*.csv;*.jsonl)",
            ),
        )
        return take_files(got, self._runner.here.base) if got else None

    def _demo_on(self):
        """연습봇을 켠다. 이미 이 창이 켰으면 그대로. 다른 창이 켜 두었으면 OSError."""
        from marker_cli import demo

        if self._demo is None:
            self._demo = demo.make_server()
            threading.Thread(target=self._demo.serve_forever, daemon=True).start()

    def _wake_demo(self, full):
        """창을 다시 연 뒤 연습봇으로 평가하면 봇이 꺼져 있다. 그 주소의 봇이면 먼저 켠다."""
        from marker_cli import demo

        with contextlib.suppress(OSError, ValueError, AttributeError):
            bot = json.loads(Path(str(full)).read_text(encoding="utf-8"))
            at = urlsplit(str(bot.get("url")))
            if (at.hostname, at.port) == ("127.0.0.1", demo.PORT):
                self._demo_on()

    def start_demo(self):
        """봇 추가의 "예시 봇으로 해 보기": 지어낸 답을 하는 연습봇(marker demo)을 이 창 안에서 켠다. 창을 닫으면 꺼진다."""
        from marker_cli import demo

        base = self._runner.here.base
        try:
            demo.make_files(base)
            self._demo_on()
        except OSError:  # 다른 창이나 marker demo가 이미 켜 두었으면 그것을 쓴다
            if not (base / "bots" / "practice-v1.json").is_file():
                return {"ok": False, "error": "예시 봇을 켜지 못했어요"}
        full = str(base / "bots" / "practice-v1.json")
        mark_used(full, base)
        return {
            "ok": True,
            "full": full,
            "set": "data/practice.jsonl",
            "bots": bot_options(self._runner.bots_dir, base),
            "sets": question_sets(base),
        }

    def drop_files(self, files):
        """새 평가에 끌어다 놓은 파일([{name, data(base64)}]). 화면은 경로를 몰라서 내용을 받아 잠깐 적어 두고 넣는다."""
        with tempfile.TemporaryDirectory() as tmp:
            paths = []
            for f in files or []:
                path = Path(tmp) / (Path(str(f["name"])).name or "파일")
                path.write_bytes(base64.b64decode(f["data"]))
                paths.append(path)
            return take_files(paths, self._runner.here.base)

    def linked_documents(self, sig, bot):
        return linked_documents(str(sig), bot, self._runner.here.base)

    def link_folder(self, bot):
        """문서 화면의 "문서 폴더 연결". 취소하면 None."""
        import webview

        got = self._window.create_file_dialog(webview.FileDialog.FOLDER)
        if not got:
            return None
        path = got if isinstance(got, str) else got[0]
        return link_folder(str(bot), path, self._runner.here.base)

    def unlink_folder(self, bot):
        return link_folder(str(bot), None, self._runner.here.base)

    def ask_bot(self, opts):
        return self._used(opts, ask_once(opts or {}))

    def reload_with_last(self):
        """방금 끝난 검사 폴더를 맨 앞에 더해 화면 데이터를 다시 만든다."""
        out = self._runner.out_dir
        src = self._sources
        if out / "verdicts.jsonl" not in src["verdicts"]:  # 두 번 불러도 한 번만
            src["verdicts"] = [out / "verdicts.jsonl", *src["verdicts"]]
            src["answers"] = [out / "answers.jsonl", *(src["answers"] or [])]
        return self._data()

    def delete_runs(self, picks):
        """검사 목록에서 고른 검사([{i, name}])를 .trash로 옮기고 화면 데이터를 다시 만든다."""
        src = self._sources
        answers = src["answers"] or []
        gone, moved, error = [], [], None
        for p in picks or []:
            try:
                f = src["verdicts"][int(p["i"])]
                if run_name(f) != p["name"]:
                    raise ValueError("목록이 바뀌었어요. 창을 다시 열어 주세요")
                home = f.resolve().parent
                if self._runner.out_dir == home and self._runner.status()["running"]:
                    raise ValueError(f"{p['name']}: 아직 검사 중이라 지울 수 없어요")
                moved.append((home, trash_run(f)))
                gone.append(f)
            except OSError:
                error = (
                    f"{p['name']}: 다른 프로그램이 파일을 쓰고 있어서 지우지 못했어요"
                )
            except (ValueError, IndexError, KeyError, TypeError) as e:
                error = str(e)
        if moved:
            folders = {f.parent for f in gone}
            src["verdicts"] = [f for f in src["verdicts"] if f not in gone]
            src["answers"] = [f for f in answers if f.parent not in folders]
        return {"n": len(moved), "error": error, "data": self._data()}

    def _data(self):
        src = self._sources
        return build(src["verdicts"], src["answers"], src["labels"])

    def minimize(self):
        self._window.minimize()

    def toggle_maximize(self):
        if winframe.ON:
            winframe.show(self._window, maximized=not self._maximized)
        elif self._maximized:
            self._window.restore()
        else:
            self._window.maximize()

    def _on_state(self, maximized: bool):
        """창이 커지거나 돌아올 때마다 (버튼 · 더블클릭 · 윈도 단축키 모두) 버튼 모양을 맞춘다."""
        self._maximized = maximized
        self._window.evaluate_js(f"window.markerMaxed?.({str(maximized).lower()})")

    def close(self):
        self._window.destroy()

    def native_frame(self):
        """창 기능을 윈도가 맡는지 (참이면 화면이 왼쪽 · 위 가장자리도 쓴다)."""
        return winframe.ON

    def drag_edge(self, edge):
        if winframe.ON and edge in winframe.EDGES:
            winframe.drag_edge(self._window, edge)

    def resize(self, width, height):
        self._window.resize(max(900, int(width)), max(600, int(height)))


def _own_taskbar() -> None:
    """윈도 작업 표시줄이 파이썬이 아니라 MARKER로 묶고 우리 그림을 쓰게 한다. 실패해도 창은 연다."""
    if sys.platform == "win32":
        import ctypes

        with contextlib.suppress(AttributeError, OSError):
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("MARKER.ui")


def _answer(url: str, page) -> tuple[int, str, bytes]:
    """창이 부르는 주소 → (상태, 종류, 내용). 화면 두 개(/ · /old)와 원문(/page · /page.png · /find)뿐이다."""
    at = urlsplit(url)
    if at.path in ("/", "/old"):
        return 200, "text/html; charset=utf-8", page(at.path == "/old").encode("utf-8")
    if at.path == "/guide":
        return 200, "text/html; charset=utf-8", GUIDE.read_bytes()
    q = {k: v[0] for k, v in parse_qs(at.query).items()}
    try:
        path, n = q["path"], int(q.get("n", 0))
        if at.path == "/page":
            got = document_page(path, n, q.get("gold", ""), q.get("question", ""))
            return 200, "application/json", json.dumps(got).encode()
        if at.path == "/find":
            opened = read_document(path)
            got = opened if opened.get("error") else document_find(path, q["q"])
            return 200, "application/json", json.dumps(got).encode()
        if at.path == "/page.png":
            # 목록 밖의 파일은 안 연다
            known = path in {d["path"] for d in document_files()}
            image = page_image(path, n) if known else None
            if image:
                return 200, "image/png", image
    except (KeyError, ValueError):
        pass
    except Exception as e:  # 깨진 PDF: 창은 그대로 두고 원문 자리에만 알린다
        error = f"원문을 열지 못했어요 ({type(e).__name__})"
        return 200, "application/json", json.dumps({"error": error}).encode()
    return 404, "text/plain; charset=utf-8", b""


def serve(
    html: str, *, window: bool = True, port: int = 0, sources: dict | None = None
) -> None:
    """127.0.0.1에서만 연다. pywebview가 있으면 창으로, 없으면 브라우저로.

    html은 처음 한 번 쓴다. 예전 화면(/old)에서 평가를 더하거나 지우고 돌아오면 결과 파일을 다시 읽는다."""
    first = [html]

    def page(old: bool) -> str:
        if not old and first:
            return first.pop()
        src = sources or {"verdicts": [], "answers": None, "labels": None}
        data = build(src["verdicts"], src["answers"], src["labels"])
        return render(data, TEMPLATE if old else WORK)

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802 (http.server 이름 규칙)
            # 다른 웹사이트가 주소 이름을 바꿔서 이 PC의 결과를 읽지 못하게
            if self.headers.get("Host", "").rsplit(":", 1)[0] != "127.0.0.1":
                self.send_error(403)
                return
            status, kind, body = _answer(self.path, page)
            self.send_response(status)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):  # 터미널을 조용하게
            pass

    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    url = f"http://127.0.0.1:{server.server_address[1]}/"
    print(f"marker ui: {url}")
    try:
        import webview  # 선택 설치: uv sync --extra ui
    except ImportError:
        webview = None
    if window and webview is not None:
        threading.Thread(target=server.serve_forever, daemon=True).start()
        api = WindowApi()
        api._runner = CheckRunner()
        sources = sources or {"verdicts": [], "answers": [], "labels": None}
        api._sources = sources  # page()와 같은 것: 평가를 더하거나 지우면 둘 다 안다
        # 화면 안의 제목줄을 쓴다 (윈도 기본 제목줄은 너무 얇아서, 12/17 조영동)
        # 윈도: 보통 창에서 제목 줄만 가림 (winframe) · 맥: 테두리 없는 창
        api._window = webview.create_window(
            "MARKER ui",
            url,
            width=1320,
            height=900,
            min_size=(900, 600),
            frameless=not winframe.ON,
            easy_drag=False,
            text_select=True,  # 없으면 pywebview가 글자 선택 · 복사를 막는다
            background_color="#121312",
            js_api=api,
        )
        api._window.events.maximized += lambda: api._on_state(True)
        api._window.events.restored += lambda: api._on_state(False)
        if winframe.ON:
            api._window.events.before_show += lambda: winframe.attach(api._window)
        _own_taskbar()
        webview.start(icon=str(ICON))
        api._runner.stop()  # 창이 없는데 평가가 계속 돌며 돈을 쓰지 않게. 받은 것은 폴더에 남는다
        server.shutdown()
        return
    if window:
        print("pywebview가 없어서 브라우저로 열어요 (창으로 보려면 uv sync --extra ui)")
        threading.Timer(0.3, partial(webbrowser.open, url)).start()
    print("끄려면 Ctrl+C")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="MARKER 개발자 화면 (결과 파일만 읽음)")
    p.add_argument(
        "verdicts",
        nargs="*",
        type=Path,
        help="판정 jsonl. 첫 파일이 지금 실행. 없으면 빈 화면",
    )
    p.add_argument(
        "--answers",
        type=Path,
        nargs="+",
        help="답 jsonl (질문 · 봇 답 · 봇이 본 조각). 여러 개 가능",
    )
    p.add_argument("--labels", type=Path, help="사람 라벨 CSV (id, version, label)")
    p.add_argument("--out", type=Path, help="창을 열지 않고 HTML 파일로만 저장")
    p.add_argument(
        "--no-window", action="store_true", help="주소만 띄우고 창 · 브라우저는 안 엶"
    )
    p.add_argument("--port", type=int, default=0)
    a = p.parse_args(argv)
    from dotenv import load_dotenv

    load_dotenv(_places().env_file)  # 키가 있는지만 보려고 (값은 화면에 안 넣음)
    data = build(a.verdicts, a.answers, a.labels)
    if a.out:
        html = render(data)
        a.out.write_text(html, encoding="utf-8")
        print(f"저장: {a.out}")
        return 0
    serve(
        render(data, WORK),
        window=not a.no_window,
        port=a.port,
        sources={"verdicts": a.verdicts, "answers": a.answers, "labels": a.labels},
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
