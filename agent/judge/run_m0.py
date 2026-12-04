"""m0로 저장된 챗봇 답을 한꺼번에 채점하고 요약한다. LLM은 부르지 않는다.

실행 (agent 폴더에서):
    python -m judge.run_m0 --answers <answers-tune.jsonl> --out <m0-tune.jsonl>
    python -m judge.run_m0 --answers ... --out ... --labels <labels.csv>   # 사람 라벨과 비교

--labels CSV는 id, version, label(정답/부분/오답) 세 칸. 라벨 시트 결과를 key.csv로 풀어서 만든다.
답 · 결과 · 라벨 파일은 data/ 아래에 두고 커밋하지 않는다.
"""

from __future__ import annotations

import argparse
import ast
import csv
import json
from collections import Counter
from pathlib import Path

from judge.rule import judge

GRADE_POINT = {"정답": 1.0, "부분": 0.5, "오답": 0.0}


def _parse(value, default):
    """answers-tune.jsonl은 sources · gold_pages가 파이썬 표기 문자열로 들어 있을 수 있다."""
    if value in (None, ""):
        return default
    if isinstance(value, str):
        try:
            return json.loads(value)
        except json.JSONDecodeError:
            return ast.literal_eval(value)
    return value


def load_answers(path: Path) -> list[dict]:
    """(id, version)마다 마지막 성공 답 하나만 남긴다 (실패 후 다시 받은 줄이 있음)."""
    rows: dict[tuple[str, str], dict] = {}
    for line in open(path, encoding="utf-8"):
        if not line.strip():
            continue
        r = json.loads(line)
        r["sources"] = _parse(r.get("sources"), [])
        r["gold_pages"] = [int(p) for p in _parse(r.get("gold_pages"), [])]
        key = (str(r["id"]), r["version"])
        if key in rows and "error" not in rows[key] and "error" in r:
            continue
        rows[key] = r
    return list(rows.values())


def load_labels(path: Path) -> dict[tuple[str, str], str]:
    with open(path, encoding="utf-8-sig", newline="") as fp:
        return {(str(r["id"]), r["version"]): r["label"].strip() for r in csv.DictReader(fp) if r.get("label")}


def summarize(results: list[dict], labels: dict[tuple[str, str], str] | None = None) -> dict:
    out: dict = {"n": len(results)}
    for ver in sorted({r["botVersion"] for r in results}):
        rs = [r for r in results if r["botVersion"] == ver]
        hits = [r["checks"]["page_hit"] for r in rs if r["checks"]["page_hit"] is not None]
        out[ver] = {
            "n": len(rs),
            "grade": dict(Counter(r["grade"] for r in rs)),
            "verdict": dict(Counter(r["verdict"] for r in rs)),
            "m0_point": round(sum(GRADE_POINT[r["grade"]] for r in rs) / len(rs), 3),
            "page_hit": round(sum(hits) / len(hits), 3) if hits else None,
            "flags": dict(Counter(f for r in rs for f in r["flags"])),
        }
    if labels:
        paired = [(r, labels[(str(r["questionId"]), r["botVersion"])]) for r in results
                  if (str(r["questionId"]), r["botVersion"]) in labels]
        agree = [r["grade"] == h for r, h in paired]
        out["labels"] = {
            "n": len(paired),
            "agreement": round(sum(agree) / len(agree), 3) if agree else None,
            "confusion": dict(Counter(f"사람 {h} → m0 {r['grade']}" for r, h in paired)),
        }
        for ver in sorted({r["botVersion"] for r, _ in paired}):
            ps = [(r, h) for r, h in paired if r["botVersion"] == ver]
            out["labels"][ver] = {
                "human_point": round(sum(GRADE_POINT.get(h, 0) for _, h in ps) / len(ps), 3),
                "m0_point": round(sum(GRADE_POINT[r["grade"]] for r, _ in ps) / len(ps), 3),
            }
        # 사람과 가장 크게 어긋난 줄 (정답↔오답이 먼저)
        gap = lambda rh: abs(GRADE_POINT[rh[0]["grade"]] - GRADE_POINT.get(rh[1], 0))
        out["labels"]["top_disagreements"] = [
            {"id": r["questionId"], "version": r["botVersion"], "human": h, "m0": r["grade"], "reason": r["reason"]}
            for r, h in sorted(paired, key=gap, reverse=True)[:10] if gap((r, h)) > 0
        ]
    return out


def main() -> None:
    p = argparse.ArgumentParser(description="MARKER m0 (규칙 채점)")
    p.add_argument("--answers", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--labels", type=Path)
    a = p.parse_args()

    answers = load_answers(a.answers)
    results = [judge(r) for r in answers]
    a.out.parent.mkdir(parents=True, exist_ok=True)
    with open(a.out, "w", encoding="utf-8") as fp:
        for r in results:
            fp.write(json.dumps(r, ensure_ascii=False) + "\n")
    summary = summarize(results, load_labels(a.labels) if a.labels else None)
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    print(f"저장: {a.out}")


if __name__ == "__main__":
    main()
