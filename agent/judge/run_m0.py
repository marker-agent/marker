"""m0로 저장된 챗봇 답을 한꺼번에 채점하고 요약한다. LLM은 부르지 않는다.

실행 (agent 폴더에서):
    python -m judge.run_m0 --answers <answers-tune.jsonl> --out <m0-tune.jsonl>
    python -m judge.run_m0 --answers ... --out ... --labels <labels.csv>   # 사람 라벨과 비교

--labels CSV는 id, version, label(정답/부분/오답) 세 칸. 라벨 시트 결과를 key.csv로 풀어서 만든다.
  같은 버전의 봇이 여러 개면 bot 칸(봇 이름)을 더해 id, bot, version, label로 쓴다 (#68).

봇은 (봇 이름 botName, 버전)으로 나눈다. 봇 이름이 없는 예전 답 파일은 버전만으로 나눈다 (전과 같음).
답 · 결과 · 라벨 파일은 data/ 아래에 두고 커밋하지 않는다.
"""

from __future__ import annotations

import argparse
import ast
import csv
import json
import math
from collections import Counter, defaultdict
from pathlib import Path

from judge.rule import judge

GRADE_POINT = {"정답": 1.0, "부분": 0.5, "오답": 0.0}

# 재현율 · 정밀도용 두 칸 접기 (team-context.md "MARKER 채점기 지표", 양성 = 틀린 답)
# 저장은 3칸 · 8가지 판정 그대로 두고, 지표를 셀 때만 틀림 / 맞음으로 묶는다.
# 이 표는 "재는 자"라서 m 버전과 상관없이 8가지를 다 갖고 있어야 한다 (지금 m0가 안 내는 판정도).
# 표에 없는 판정은 계산에서 빠지는데, 말없이 빠지지 않게 recall_precision()이 뺀 개수를 같이 낸다.
VERDICT_TO_BINARY = {
    "grounded": "맞음",
    "unknown_ok": "맞음",  # 함정 질문에 거절 = 맞음
    "clarified": "맞음",  # 애매한 질문에 되물음 = 맞음 (data-format.md: 사람 라벨 정답)
    "partial": "틀림",  # 재현율 · 정밀도 계산에서만 틀림
    "hallucination": "틀림",
    "contradiction": "틀림",
    "missed": "틀림",  # 답이 있는데 거절 = 틀림
    # duplicate는 빼고 계산
}
LABEL_TO_BINARY = {"정답": "맞음", "부분": "틀림", "오답": "틀림"}


def wilson(k: int, n: int, z: float = 1.96) -> list[float] | None:
    """비율 k/n의 Wilson 95% 구간 [아래, 위]. n이 0이면 None.
    문항이 적어서 숫자 하나만 보면 우연인지 모르니, 재현율 · 정밀도 옆에 같이 둔다 (영동님 요청)."""
    if not n:
        return None
    p = k / n
    d = 1 + z * z / n
    center = (p + z * z / (2 * n)) / d
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return [round(max(0.0, center - half), 3), round(min(1.0, center + half), 3)]


def binary_metrics(pairs: list[tuple[str, str]]) -> dict:
    """(사람, 채점기) 두 칸 판정 쌍으로 혼동행렬 · 재현율 · 정밀도를 낸다. 양성 = 틀림.
    0으로 나누게 되면 None. 숫자 옆에 "몇 개 중 몇 개"와 Wilson 95% 구간(*_ci)을 같이 둔다."""
    tp = sum(h == "틀림" and j == "틀림" for h, j in pairs)
    fn = sum(h == "틀림" and j == "맞음" for h, j in pairs)
    fp = sum(h == "맞음" and j == "틀림" for h, j in pairs)
    tn = sum(h == "맞음" and j == "맞음" for h, j in pairs)
    ratio = lambda a, b: round(a / b, 3) if b else None
    return {
        "n": len(pairs),
        "confusion": {"TP": tp, "FN": fn, "FP": fp, "TN": tn},
        "recall": ratio(tp, tp + fn),
        "recall_of": f"{tp}/{tp + fn}",  # 진짜 틀린 답 중 잡은 수
        "recall_ci": wilson(tp, tp + fn),
        "precision": ratio(tp, tp + fp),
        "precision_of": f"{tp}/{tp + fp}",  # 틀렸다고 한 것 중 진짜 틀린 수
        "precision_ci": wilson(tp, tp + fp),
        # "전부 틀림"으로 찍었을 때의 정밀도 (= 틀린 답 비율). 정밀도가 이보다 높아야 의미가 있다
        "all_wrong_precision": ratio(tp + fn, len(pairs)),
    }


def recall_precision(paired: list[tuple[dict, str]]) -> dict:
    """사람 라벨과 짝지은 판정으로 재현율 · 정밀도를 낸다. duplicate · 판정 실패(null) · 모르는 라벨은 뺀다.
    뺀 줄은 excluded에 이유별 개수로 남긴다 (빼서 숫자가 좋아 보이지 않게, judging.md "판정 검사").
    참고용으로 채점기가 거절이라고 본 줄을 뺀 값도 같이 낸다 (거절은 쉽게 잡혀 숫자를 부풀림)."""
    rows, excluded = [], Counter()
    for r, h in paired:
        v = r.get("verdict")
        if h not in LABEL_TO_BINARY:
            excluded[f"사람 라벨 {h}"] += 1
        elif v not in VERDICT_TO_BINARY:
            excluded["판정 실패(null)" if v is None else v] += 1
        else:
            rows.append((r, LABEL_TO_BINARY[h], VERDICT_TO_BINARY[v]))
    out = binary_metrics([(h, j) for _, h, j in rows])
    out["excluded"] = dict(excluded)
    out["without_refusal"] = binary_metrics(
        [(h, j) for r, h, j in rows if not r["checks"].get("refusal")]
    )
    return out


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


def answer_key(qid, bot: str | None, version: str) -> tuple:
    """답 · 판정 · 라벨을 짝짓는 키. 봇 이름이 있으면 (id, 봇, 버전), 없으면 예전처럼 (id, 버전)."""
    return (str(qid), bot, version) if bot else (str(qid), version)


def group_name(bot: str | None, version: str) -> str:
    """요약을 묶는 이름. 예: 'alvin777-max · v1-finance' (봇 이름이 없으면 버전만)."""
    return f"{bot} · {version}" if bot else version


def load_answers(path: Path) -> list[dict]:
    """(id, 봇, 버전)마다 마지막 성공 답 하나만 남긴다 (실패 후 다시 받은 줄이 있음)."""
    rows: dict[tuple, dict] = {}
    for line in open(path, encoding="utf-8"):
        if not line.strip():
            continue
        r = json.loads(line)
        r["sources"] = _parse(r.get("sources"), [])
        r["gold_pages"] = [int(p) for p in _parse(r.get("gold_pages"), [])]
        key = answer_key(r["id"], r.get("botName"), r["version"])
        if key in rows and "error" not in rows[key] and "error" in r:
            continue
        rows[key] = r
    return list(rows.values())


def load_labels(path: Path) -> dict[tuple, str]:
    with open(path, encoding="utf-8-sig", newline="") as fp:
        return {
            answer_key(r["id"], (r.get("bot") or "").strip() or None, r["version"]): r[
                "label"
            ].strip()
            for r in csv.DictReader(fp)
            if r.get("label")
        }


def pair_labels(
    results: list[dict], labels: dict[tuple, str]
) -> list[tuple[dict, str]]:
    """판정과 사람 라벨을 짝짓는다.

    - 라벨에 bot 칸이 있으면 (질문, 봇, 버전)으로
    - 라벨에 bot 칸이 없으면 (질문, 버전)으로. v2부터는 장르마다 봇 하나라 이게 기본이에요.
      이때 같은 (질문, 버전)에 봇이 둘 이상이면 어느 봇 라벨인지 몰라서 에러 (말없이 0개로 두지 않음)
    """
    with_bot = any(len(k) == 3 for k in labels)
    if with_bot:
        key = lambda r: answer_key(r["questionId"], r.get("botName"), r["botVersion"])
        return [(r, labels[key(r)]) for r in results if key(r) in labels]

    key = lambda r: (str(r["questionId"]), r["botVersion"])
    bots = defaultdict(set)
    for r in results:
        if key(r) in labels:
            bots[key(r)].add(r.get("botName"))
    mixed = {k: sorted(b, key=str) for k, b in bots.items() if len(b) > 1}
    if mixed:
        (qid, ver), names = next(iter(mixed.items()))
        raise ValueError(
            f"라벨에 bot 칸이 없는데 같은 버전({ver})의 봇이 여럿이에요: {names} (예: 질문 {qid}). "
            "라벨 CSV에 bot 칸을 넣어 주세요 (id, bot, version, label)"
        )
    return [(r, labels[key(r)]) for r in results if key(r) in labels]


def summarize(results: list[dict], labels: dict[tuple, str] | None = None) -> dict:
    out: dict = {"n": len(results)}
    for name in sorted(
        {group_name(r.get("botName"), r["botVersion"]) for r in results}
    ):
        rs = [
            r for r in results if group_name(r.get("botName"), r["botVersion"]) == name
        ]
        hits = [
            r["checks"]["page_hit"] for r in rs if r["checks"]["page_hit"] is not None
        ]
        out[name] = {
            "n": len(rs),
            "grade": dict(Counter(r["grade"] for r in rs)),
            "verdict": dict(Counter(r["verdict"] for r in rs)),
            "m0_point": round(sum(GRADE_POINT[r["grade"]] for r in rs) / len(rs), 3),
            "page_hit": round(sum(hits) / len(hits), 3) if hits else None,
            "flags": dict(Counter(f for r in rs for f in r["flags"])),
        }
    if labels:
        # 모르는 사람 라벨(옛 이름 '틀림' · '거절' 등)은 여기서 한 번에 빼고, 아래 모든 숫자를 아는 라벨로만 센다 (#72).
        # 전에는 재현율 · 정밀도만 뺐고 일치율 · 사람 점수에는 섞여서, 일치율이 깎이는데 불일치 목록엔 안 보였다.
        all_paired = pair_labels(results, labels)
        paired = [(r, h) for r, h in all_paired if h in GRADE_POINT]
        unknown = Counter(
            f"사람 라벨 {h}" for _, h in all_paired if h not in GRADE_POINT
        )
        agree = [r["grade"] == h for r, h in paired]
        out["labels"] = {
            "n": len(paired),
            "excluded": dict(unknown),
            "agreement": round(sum(agree) / len(agree), 3) if agree else None,
            "confusion": dict(
                Counter(f"사람 {h} → m0 {r['grade']}" for r, h in paired)
            ),
            "binary": recall_precision(
                all_paired
            ),  # 재현율 · 정밀도는 #63 그대로: 스스로 빼고 excluded에 남김
        }
        for name in sorted(
            {group_name(r.get("botName"), r["botVersion"]) for r, _ in paired}
        ):
            ps = [
                (r, h)
                for r, h in paired
                if group_name(r.get("botName"), r["botVersion"]) == name
            ]
            out["labels"][name] = {
                "human_point": round(sum(GRADE_POINT[h] for _, h in ps) / len(ps), 3),
                "m0_point": round(
                    sum(GRADE_POINT[r["grade"]] for r, _ in ps) / len(ps), 3
                ),
            }
        # 사람과 가장 크게 어긋난 줄 (정답↔오답이 먼저)
        gap = lambda rh: abs(GRADE_POINT[rh[0]["grade"]] - GRADE_POINT[rh[1]])
        out["labels"]["top_disagreements"] = [
            {
                "id": r["questionId"],
                "bot": r.get("botName"),
                "version": r["botVersion"],
                "human": h,
                "m0": r["grade"],
                "reason": r["reason"],
            }
            for r, h in sorted(paired, key=gap, reverse=True)[:10]
            if gap((r, h)) > 0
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
    lab = summary.get("labels", {})
    dropped = {
        **lab.get("binary", {}).get("excluded", {}),
        **lab.get("excluded", {}),
    }  # 같은 줄을 두 번 세지 않게 키로 합침
    if dropped:  # 계산에서 뺀 줄이 있으면 JSON 안쪽에만 두지 않고 눈에 띄게 (#72)
        print(f"⚠️ 계산에서 {sum(dropped.values())}줄 뺌: {dropped}")
    print(f"저장: {a.out}")


if __name__ == "__main__":
    main()
