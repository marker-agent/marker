"""표준약관과 다른 곳 찾기 → 출제 힌트 (12/30 하윤). LLM 0번, 코드로만 맞대어 봄.

왜: 봇은 '보통 보험은 이렇다'는 상식으로 답하기 쉬움. 상품이 표준과 다르게 정한 곳이 그 상식이 틀리는 곳임.
    예: 표준 '보험계약대출'은 대출을 받을 수 있다고 하는데, 어떤 상품은 같은 제목 아래 '운용하지 않습니다'.
어떻게: 제목이 같은 조끼리 문장을 맞대어 네 가지를 찾음.
    뒤집힘  비슷한 문장인데 한쪽만 '않 · 없 · 제외' / 또는 조 전체가 짧은 부정문으로 바뀜
    숫자    비슷한 문장인데 기간 · 비율 · 금액이 다름
    추가    같은 조에 상품에만 있는 문장
    없음    표준에 있는 조가 상품 어디에도 없음
지킬 것: 힌트는 어디를 물을지 고르는 데만 씀. 정답 · 근거 · 채점은 늘 상품 문서 (표준 문장은 정답에 안 들어감).
    보험 문서가 아니면 맞는 조가 MIN_SAME개보다 적어 아무것도 안 나옴.
표준약관 파일은 금융감독원 보험업감독업무시행세칙 별표 15 (`load`). 종류(생명 · 질병상해 · 실손 …)는 조 제목이 가장 많이
겹치는 것으로 코드가 고름.
"""

from __future__ import annotations

import json
import re
from difflib import SequenceMatcher
from pathlib import Path

from agentic import rules

MIN_SAME = 10  # 제목이 같은 조가 이보다 적으면 표준을 따르는 문서가 아님
NEAR = 0.6  # 같은 문장을 고쳐 쓴 것으로 볼 만큼 비슷함
SAME = 0.5  # 표준에 있는 말로 볼 겹침
GRAM = 6
CAP = {"뒤집힘": 12, "숫자": 12, "추가": 20}
# 상품마다 다른 게 당연한 조 · 뜻풀이 조 (다르다는 게 힌트가 안 됨)
SKIP = re.compile(r"목적|용어|지급사유$|준거법|약관의해석|관할법원")
_REFS = re.compile(
    r"제\s*\d+\s*(?:조(?:의\s*\d+)?|항|호|관)(?:\s*[(（][^()（）]*[)）])?"
)
_STAMP = re.compile(
    r"[<〈][^<>〈〉]*(?:개정|신설|삭제)?[^<>〈〉]*\d{4}\.[^<>〈〉]*[>〉]"
)
_CUT = re.compile(r"(?<=다\.)|(?=[①-⑳❶-❿➀-➉])|(?<=\n)(?=\s*(?:\d{1,2}|[가-하])\.\s?\D)")
_NO = re.compile(r"않|없|아니|못|제외|불가")
_NUM = re.compile(r"\d[\d,.]*\s*(?:영업일|개월|만원|억원|일|년|월|회|%|원|세|배|시간)")


def _bare(s: str) -> str:
    return re.sub(r"[^가-힣0-9A-Za-z%]", "", _REFS.sub("", _STAMP.sub("", s)))


def _grams(s: str) -> set[str]:
    return {s[i : i + GRAM] for i in range(len(s) - GRAM + 1)}


def _share(s: str, pool: set[str]) -> float:
    g = _grams(s)
    return len(g & pool) / len(g) if g else 0.0


def _nums(s: str) -> set[str]:
    # 줄바꿈이 숫자와 단위 사이를 끊는 일이 많아 빈칸부터 없앰 ("3영 업일")
    s = re.sub(
        r"^\s*\d{1,2}\.\s?(?=\D)", "", s
    )  # 목록 번호 ("1. 회사가"를 1회로 읽지 않게)
    flat = re.sub(r"[\s,]", "", _REFS.sub("", _STAMP.sub("", s)))
    return set(_NUM.findall(flat))


def _raw_at(text: str, at: int) -> int:
    """rules._tight로 줄인 글의 자리 → 원래 글의 자리."""
    lo, hi = 0, len(text)
    while lo < hi:
        mid = (lo + hi) // 2
        if len(rules._tight(text[:mid])) < at:
            lo = mid + 1
        else:
            hi = mid
    while lo < len(text) and text[lo].isspace():
        lo += 1
    return lo


def articles(pages: list[dict]) -> list[dict]:
    """조항 [{doc, part, title, page, text}]. 다음 조 제목 앞까지가 그 조의 글."""
    text = {(p["doc_id"], p["page"]): p["text"] for p in pages}
    out = []
    for doc, heads in rules._articles(pages).items():
        nums = sorted(n for d, n in text if d == doc)
        for h, nxt in zip(heads, [*heads[1:], None]):
            if not h["no"]:
                continue
            end = (nxt["page"], nxt["at"]) if nxt else (nums[-1], 10**9)
            body = ""
            for n in nums:
                if not h["page"] <= n <= end[0]:
                    continue
                t = text[doc, n]
                a = _raw_at(t, h["at"]) if n == h["page"] else 0
                b = _raw_at(t, end[1]) if n == end[0] else len(t)
                body += t[a:b] + "\n"
            title = _bare(h["name"].split("조 ", 1)[-1])
            head = re.match(
                r"\s*제\s*\d+\s*조\s*[(\[【].*?[)\]】](?=[^)\]】])", body, re.S
            )
            out.append(
                {
                    "doc": doc,
                    "part": h["part"],
                    "title": title,
                    "name": h["name"],
                    "page": h["page"],
                    "text": body[head.end() :] if head else body,
                }
            )
    return out


def parse(pages: list[dict]) -> dict[str, list[dict]]:
    """별표 15 쪽들 → {종류: [{title, text}]}. '□생명보험' 같은 머리에서 종류가 바뀜."""
    kinds: dict[str, list[dict]] = {}
    now = ""
    for p in pages:
        for part in re.split(r"(?m)^(?=□)", p["text"]):
            if part.startswith("□"):
                now = re.split(r"[<(\n]", part[1:], maxsplit=1)[0].strip()
            if now:
                kinds.setdefault(now, []).append({**p, "doc_id": now, "text": part})
    out = {}
    for k, ps in kinds.items():
        merged: dict[int, dict] = {}
        for p in ps:
            if p["page"] in merged:
                merged[p["page"]]["text"] += p["text"]
            else:
                merged[p["page"]] = p
        # 한 머리 아래 약관이 여럿이면 (손해보험 = 화재 · 자동차 …) 제1조가 다시 나올 때마다 따로
        parts: dict[int, list[dict]] = {}
        for a in articles(list(merged.values())):
            parts.setdefault(a["part"], []).append({"title": a["title"], "text": a["text"]})  # fmt: skip
        for i, got in enumerate(parts.values()):
            if len(got) >= MIN_SAME:
                out[f"{k} {i + 1}" if i else k] = got
    return out


def load(path: str | Path) -> dict[str, list[dict]]:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def _title_match(a: str, b: str) -> bool:
    if a == b:
        return True
    short, long = sorted((a, b), key=len)
    return len(short) >= 5 and (short in long or SequenceMatcher(None, a, b).ratio() >= 0.8)  # fmt: skip


def _ends_no(s: str) -> bool:
    """문장의 결론이 부정인가 (앞쪽 조건의 '않은 경우'는 안 봄)."""
    return bool(_NO.search(re.sub(r"\s", "", s)[-14:]))


def _sentences(text: str) -> list[str]:
    got = (re.sub(r"\s+", " ", x).strip() for x in _CUT.split(text))
    return [x for x in got if len(_bare(x)) >= 12]


def pick(std: dict[str, list[dict]], arts: list[dict]) -> str:
    """제목이 가장 많이 겹치는 표준의 종류 (MIN_SAME보다 적으면 "")."""
    titles = {a["title"] for a in arts}
    n = {k: sum(any(_title_match(x["title"], t) for t in titles) for x in v) for k, v in std.items()}  # fmt: skip
    # 개수만 보면 조가 많은 표준이 이김 → 그 표준의 조 가운데 몇 %가 이 문서에 있나로 고름
    best = max(n, key=lambda k: n[k] / len(std[k]) * (n[k] >= MIN_SAME), default="")
    return best if best and n[best] >= MIN_SAME else ""


def compare(std: dict[str, list[dict]], pages: list[dict]) -> list[dict]:
    """→ [{kind, doc, page, article, text, standard}]. 문서마다 표준의 종류를 따로 고름."""
    out: list[dict] = []
    for doc in dict.fromkeys(p["doc_id"] for p in pages):
        mine = [p for p in pages if p["doc_id"] == doc]
        arts = articles(mine)
        kind = pick(std, arts)
        if not kind:
            continue
        base = std[kind]
        every = _grams(_bare(" ".join(x["text"] for x in base)))
        whole = _grams(_bare(" ".join(p["text"] for p in mine)))
        seen: set[str] = set()
        for x in base:
            if SKIP.search(x["title"]):
                continue
            same = [a for a in arts if _title_match(x["title"], a["title"])]
            if not same and _share(_bare(x["text"]), whole) < 0.3:
                out.append(_row("없음", doc, 0, x["title"], "", x["text"]))
            for a in same:
                for r in _article(x, a, every):
                    key = _bare(r["text"])
                    if key not in seen:
                        seen.add(key)
                        out.append({**r, "doc": doc})
    return out


def _row(kind, doc, page, article, text, standard) -> dict:
    standard = re.sub(r"\s+", " ", _STAMP.sub("", standard)).strip()
    return {
        "kind": kind,
        "doc": doc,
        "page": page,
        "article": article,
        "text": text,
        "standard": standard[:200],
    }


def _article(x: dict, a: dict, every: set[str]) -> list[dict]:
    theirs = _sentences(x["text"])
    ours = _sentences(a["text"])
    if ours and len(_bare(a["text"])) < 80 and _NO.search(a["text"]) and not _NO.search(theirs[0] if theirs else ""):  # fmt: skip
        return [_row("뒤집힘", a["doc"], a["page"], a["name"], " ".join(ours), " ".join(theirs[:2]))]  # fmt: skip
    known = _nums(x["text"])
    out = []
    for s in ours:
        if s.startswith("["):  # 약관 옆의 용어 풀이 상자
            continue
        b = _bare(s)
        near, best = 0.0, ""
        for t in theirs:
            r = SequenceMatcher(None, b, _bare(t), autojunk=False).ratio()
            if r > near:
                near, best = r, t
        if near >= NEAR:
            if _ends_no(s) != _ends_no(best) and s.endswith("다.") and best.endswith("다."):  # fmt: skip
                out.append(_row("뒤집힘", a["doc"], a["page"], a["name"], s, best))
            elif _nums(s) - known:  # 표준의 그 조 어디에도 없는 숫자
                out.append(_row("숫자", a["doc"], a["page"], a["name"], s, best))
        elif _share(b, every) < SAME and s.endswith("다."):
            out.append(_row("추가", a["doc"], a["page"], a["name"], s, ""))
    return out


def _weight(r: dict) -> int:
    """추가된 문장 가운데 답이 갈리는 것(숫자 · 단서 · 부정)부터."""
    t = r["text"]
    return bool(_nums(t)) + ("다만" in t or "불구하고" in t) + bool(_NO.search(t))


def hints(rows: list[dict]) -> str:
    """출제에 넘길 글. 종류마다 CAP개까지. '없음'은 근거로 쓸 문장이 문서에 없어 기록만 하고 힌트로는 안 줌."""
    out = []
    for kind, cap in CAP.items():
        for r in sorted((r for r in rows if r["kind"] == kind), key=_weight, reverse=True)[:cap]:  # fmt: skip
            was = f" (표준: {r['standard']})" if r["standard"] else ""
            out.append(f"- [{kind}] {r['article']}: {r['text'][:300]}{was}")
    return "\n".join(out)
