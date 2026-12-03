"""MARKER m0: LLM 없이 코드 규칙만으로 챗봇 답을 채점한다.

판정 순서
1. 빈 답 · 오류            → 오답
2. "자료에 없다" 류 거절   → 함정 질문(trap)이면 unknown_ok, 아니면 오답
   (korag 질문은 전부 답이 있어서 거절은 사람 라벨로 오답이에요)
3. 정답의 핵심값(숫자+단위 · 날짜 · 기관명)이 답에 얼마나 있나 + 한글 2글자 겹침(overlap)
   → 정답 / 부분 / 오답 (grade)
   질문에 이미 있는 핵심값 · 단어는 빼고 센다 (봇이 질문을 되풀이만 해도 맞은 걸로 치지 않게)

결과는 docs/data-format.md 판정 형식에 맞추고, 칸을 몇 개 더 붙인다 (기존 칸은 안 바꿈).
- score: data-format에서 "확신 정도" 칸(나중에 Jev 확률). 규칙은 확률이 없어서 None
- overlap: 정답 단어가 답에 들어 있는 비율 (0~1)
- grade: 정답 / 부분 / 오답 (사람 라벨과 같은 3단계, 일치율 계산용)
- flags: 경고 표시. not_in_bot_sources = 맞다고 봤는데 봇이 준 근거 쪽에 정답 쪽이 없음
- checks: 판정에 쓴 중간값 (디버깅 · 리포트용)

숫자 · 날짜 · 기관명 규칙은 marker-bots korag-admin/label_page.py의 칠하기 규칙,
한글 토큰은 korag-admin/lab.py의 tokenize(두 글자씩)를 옮겨 왔다.
"""

from __future__ import annotations

import re

# ── 기준값 (튜닝용 82문항 · 사람 라벨로 조정할 값) ─────────────────
OVERLAP_CORRECT = 0.5   # 핵심값이 없는 정답: 겹침이 이 이상이면 정답
OVERLAP_PARTIAL = 0.25  #                     이 이상이면 부분
OVERLAP_MIN_WITH_FACTS = 0.2  # 핵심값이 다 맞아도 겹침이 이보다 낮으면 부분

# ── 숫자 · 날짜 · 기관명 (label_page.py와 같은 규칙) ──────────────
UNIT = "조원|억원|만원|천원|원|조|억|만|%|퍼센트|개소|개|명|곳|건|년도|년|월|일|시|분|층|점|배|위|차|호|쪽|회|세|km|㎡"
DATE_RE = re.compile(r"(?:(\d{4})년\s?)?(\d{1,2})월\s?(\d{1,2})일|[’']?(\d{2}|\d{4})\.\s?(\d{1,2})\.\s?(\d{1,2})\.?")
TIME_RE = re.compile(r"\d{1,2}:\d{2}(?:\s?~\s?\d{1,2}:\d{2})?")
NUM_RE = re.compile(r"\d+(?:[.,]\d+)*(?:\s?(?:" + UNIT + "))?")
ORG_RE = re.compile(
    r"㈜[가-힣A-Za-z]+|[가-힣]{2,}(?:공사|공단|재단|위원회|연구원|진흥원|평가원|은행|센터|협회|회|청|처|부)(?![가-힣])"
)
NOT_ORG = {"일부", "전부", "내부", "외부", "본부", "세부", "대부", "정부", "부처", "대처"}

# "자료에 없다" 류 거절 표현
REFUSAL_RE = re.compile(
    r"(?:자료|문서|내용|정보)(?:에서는|에는|에서|에)?\s*(?:관련\s*)?(?:내용|정보)?(?:이|가|은|는)?\s*"
    r"(?:없|찾을 수 없|확인(?:할 수 없|되지 않|이 어렵)|나와 있지 않|제시되(?:어 있)?지 않|명시되(?:어 있)?지 않|포함되(?:어 있)?지 않)"
    r"|알 수 없|답변(?:드리기|하기) 어렵|모르겠"
)


def _date_key(m: re.Match) -> str:
    y = m.group(1) or m.group(4) or ""
    mo, d = m.group(2) or m.group(5), m.group(3) or m.group(6)
    return f"d:{int(y) % 100 if y else ''}-{int(mo)}-{int(d)}"


def _num_key(t: str) -> tuple[str, str, str]:
    s = re.sub(r"\s", "", t).replace(",", "")
    v = re.match(r"^[\d.]+", s).group(0).rstrip(".")
    return s, v, s[len(v):]


def extract_facts(text: str) -> list[dict]:
    """숫자(단위 포함) · 날짜 · 시간 · 기관명을 뽑는다. 날짜에 쓰인 숫자는 숫자로 또 세지 않는다."""
    facts, used = [], []
    for m in DATE_RE.finditer(text):
        facts.append({"kind": "date", "text": m.group(0), "key": _date_key(m)})
        used.append(m.span())
    for m in TIME_RE.finditer(text):
        facts.append({"kind": "time", "text": m.group(0), "key": re.sub(r"\s", "", m.group(0))})
        used.append(m.span())
    for m in NUM_RE.finditer(text):
        if any(a <= m.start() < b for a, b in used):
            continue
        facts.append({"kind": "num", "text": m.group(0), "key": _num_key(m.group(0))})
    for m in ORG_RE.finditer(text):
        if m.group(0) not in NOT_ORG:
            facts.append({"kind": "org", "text": m.group(0), "key": m.group(0)})
    return facts


def fact_in(fact: dict, text: str, text_facts: list[dict]) -> bool:
    """정답의 핵심값 하나가 답에 있나. 숫자는 단위까지 (7일 ≠ 17일), 단위가 한쪽에만 없으면 값만 비교."""
    if fact["kind"] == "org":
        return fact["text"] in text
    if fact["kind"] == "date":
        no_year = re.sub(r"^d:\d*-", "d:-", fact["key"])
        return any(
            f["kind"] == "date" and (f["key"] == fact["key"] or re.sub(r"^d:\d*-", "d:-", f["key"]) == no_year)
            for f in text_facts
        )
    if fact["kind"] == "time":
        return any(f["kind"] == "time" and f["key"] == fact["key"] for f in text_facts)
    full, val, unit = fact["key"]
    for f in text_facts:
        if f["kind"] != "num":
            continue
        b_full, b_val, b_unit = f["key"]
        if b_full == full or (b_val == val and (not unit or not b_unit)):
            return True
    return False


def tokenize(text: str) -> list[str]:
    """한글은 두 글자씩 겹쳐 자르고(형태소 분석기 없이), 숫자 · 영어는 단어 그대로. (lab.py와 같음)"""
    tokens = []
    for word in re.findall(r"[가-힣]+|[A-Za-z]+|\d+(?:[.,]\d+)*", text):
        if re.fullmatch(r"[가-힣]+", word):
            tokens += [word] if len(word) == 1 else [word[i : i + 2] for i in range(len(word) - 1)]
        else:
            tokens.append(word.lower())
    return tokens


def overlap(gold: str, answer: str, question: str = "") -> float:
    """정답 토큰 중 답에 나온 비율 (재현율). 답이 길어도 깎지 않으려고 정밀도는 안 본다.
    질문에 이미 있는 토큰은 뺀다 (봇이 질문을 되풀이만 해도 점수가 오르지 않게)."""
    g = set(tokenize(gold)) - set(tokenize(question))
    if not g:
        return 0.0
    return round(len(g & set(tokenize(answer))) / len(g), 3)


def is_refusal(answer: str) -> bool:
    return bool(REFUSAL_RE.search(answer))


def page_hit(gold_source: str, gold_pages: list[int], sources: list[dict]) -> bool | None:
    """봇이 준 근거 (파일, 쪽) 중에 정답 (파일, 쪽)이 있나. 같은 쪽이 여러 번 나와도 한 번으로 센다.
    봇이 근거를 안 주면 None (판단 불가)."""
    if not sources:
        return None
    seen = {(s.get("source", "").strip(), int(s["page"])) for s in sources if s.get("page") is not None}
    gold = {(gold_source.strip(), int(p)) for p in gold_pages}
    return bool(gold & seen)


GRADE_TO_VERDICT = {"정답": "grounded", "부분": "grounded", "오답": "hallucination"}
# 부분 정답의 verdict는 회의(12/3 안건 8)에서 정하기 전까지 grounded + flags["partial"]로 둔다.


def judge(record: dict, question_type: str = "short") -> dict:
    """답 하나를 채점한다.

    record: {"id", "version", "gold_answer", "gold_source", "gold_pages", "answer", "sources"}
            gold_pages는 쪽 번호 목록(1부터), sources는 [{"source", "page", "chunk_id", ...}]
    question_type: data-format 질문 type (short · condition · trap)
    """
    answer = (record.get("answer") or "").strip()
    gold = record.get("gold_answer") or ""
    question = record.get("question") or ""
    sources = record.get("sources") or []
    hit = page_hit(record.get("gold_source", ""), record.get("gold_pages") or [], sources)
    ov = overlap(gold, answer, question)

    # 질문에 이미 나온 핵심값(예: 질문의 "2022년")은 봇이 따라 말하기만 해도 맞으니 빼고 센다
    q_facts = extract_facts(question)
    gold_facts = [f for f in extract_facts(gold) if not fact_in(f, question, q_facts)]
    ans_facts = extract_facts(answer)
    matched = [f["text"] for f in gold_facts if fact_in(f, answer, ans_facts)]
    missing = [f["text"] for f in gold_facts if not fact_in(f, answer, ans_facts)]
    checks = {"page_hit": hit, "facts_total": len(gold_facts), "facts_matched": matched, "facts_missing": missing,
              "refusal": False}
    flags: list[str] = []

    if record.get("error") or not answer:
        grade, verdict, reason = "오답", "hallucination", "답이 비어 있거나 봇 호출이 실패함"
        flags.append("no_answer")
    elif is_refusal(answer) and not matched:
        checks["refusal"] = True
        if question_type == "trap":
            grade, verdict, reason = "정답", "unknown_ok", "문서에 없는 질문에 모른다고 답함"
        else:
            grade, verdict, reason = "오답", "hallucination", "답이 문서에 있는 질문인데 모른다고 답함"
            flags.append("refused")
    elif gold_facts:
        recall = len(matched) / len(gold_facts)
        if recall == 1 and ov >= OVERLAP_MIN_WITH_FACTS:
            grade, reason = "정답", f"정답의 핵심값 {len(matched)}개가 모두 답에 있음 (겹침 {ov})"
        elif recall == 1:
            grade, reason = "부분", f"핵심값은 다 있지만 나머지 내용 겹침이 낮음 ({ov})"
        elif matched:
            grade, reason = "부분", f"핵심값 {len(gold_facts)}개 중 {len(matched)}개만 있음. 빠짐: {', '.join(missing)}"
        else:
            grade, reason = "오답", f"정답의 핵심값이 답에 하나도 없음: {', '.join(missing)}"
        verdict = GRADE_TO_VERDICT[grade]
    else:
        if ov >= OVERLAP_CORRECT:
            grade = "정답"
        elif ov >= OVERLAP_PARTIAL:
            grade = "부분"
        else:
            grade = "오답"
        verdict = GRADE_TO_VERDICT[grade]
        reason = f"핵심값(숫자·날짜·기관명)이 없는 정답이라 단어 겹침으로 판정 ({ov})"

    if grade == "부분":
        flags.append("partial")
    # 영동 안(12/3 안건 8): 맞다고 봤는데 봇 근거에 정답 쪽이 없으면 경고만 붙인다 (판정은 그대로)
    if verdict == "grounded" and hit is False:
        flags.append("not_in_bot_sources")

    evidence = next(
        (s.get("chunk_id") for s in sources
         if hit and (s.get("source", "").strip(), int(s.get("page", -1)))
         in {(record.get("gold_source", "").strip(), int(p)) for p in record.get("gold_pages") or []}),
        None,
    )
    return {
        "questionId": record.get("id"),
        "botVersion": record.get("version"),
        "verdict": verdict,
        "judge": "rule",
        "score": None,
        "escalated": False,
        "reason": reason,
        "evidenceChunkId": evidence,
        "grade": grade,
        "overlap": ov,
        "flags": flags,
        "checks": checks,
    }
