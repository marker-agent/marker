"""평가 하나를 끝까지: DB에서 봇 · 질문 읽기 → 엔진(agent/) 실행 → 결과를 DB에 저장.

작업자(RQ)가 server/tasks.py의 run_evaluation으로 부른다. 엔진은 DB를 모르니(docs/architecture.md) 저장은 여기서 한다.
테스트하기 쉽게 DB 일(store)과 엔진(engine)을 밖에서 넣는다.

상태: run · judge_run 둘 다 queued → running → done | failed
- 엔진이 끝까지 돌고 봇이 한 번이라도 답했으면 done
- 봇이 하나도 답하지 못했거나 중간에 멈췄으면, 받은 답까지는 저장하고 failed
- 그 밖의 에러면 아무것도 저장하지 않고 failed. 에러 원문은 접속 정보가 섞일 수 있어 로그에 종류만 남긴다
  (실패 이유는 judge_run.config.fail_reason에 짧게)
- 엔진을 부르기 전에 봇 설정의 ${이름}이 모두 BOT_로 시작하는지 본다 (convert.check_env_names).
  API에서 이미 막지만, 큐에 들어간 뒤 봇 설정이 바뀌었을 수도 있어서 작업자도 다시 본다
"""

from __future__ import annotations

import json
import logging
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Protocol

from server import convert

log = logging.getLogger(__name__)


@dataclass
class Job:
    """작업자가 DB에서 읽어 온 평가 하나."""

    run_id: int
    judge_run_id: int
    bot: dict  # DB bot 줄: name, version, endpoint, config
    questions: list[dict]  # DB question 줄: id, code, type, text, expected_answer, …
    question_set_name: str


@dataclass
class TurnResult:
    question_id: int
    turn: dict
    sources: list[dict] = field(default_factory=list)


@dataclass
class Results:
    turns: list[TurnResult]
    verdicts: list[tuple[int, dict]]  # (question_id, verdict 칸)
    llm: str | None
    status: str  # done | failed


class Store(Protocol):
    def start(self, run_id: int) -> Job | None: ...
    def save(self, job: Job, results: Results) -> None: ...
    def fail(self, run_id: int, reason: str | None = None) -> None: ...


Engine = Callable[..., dict]


def read_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def build_results(
    job: Job, answers: list[dict], verdicts: list[dict], report: dict
) -> Results:
    """엔진 결과 파일 내용 → DB에 넣을 줄들. DB를 부르지 않는다."""
    ids = {str(q["code"]): q["id"] for q in job.questions}
    bot_name, bot_version = job.bot["name"], job.bot["version"]
    turns: dict[int, TurnResult] = {}
    for a in answers:
        if a.get("botName") != bot_name or a.get("botVersion") != bot_version:
            continue
        qid = ids.get(str(a.get("questionId")))
        if qid is None:
            continue
        # 같은 질문 줄이 또 있으면 마지막 줄을 쓴다 (엔진 답 파일은 덧붙이기라서)
        turns[qid] = TurnResult(
            question_id=qid,
            turn=convert.answer_to_turn(a),
            sources=convert.sources_to_rows(a),
        )

    rows = []
    for v in verdicts:
        qid = ids.get(str(v.get("questionId")))
        if qid in turns:  # 판정은 저장한 답(turn)에만 붙는다
            rows.append((qid, convert.verdict_to_row(v)))

    answered = any(not t.turn["error"] for t in turns.values())
    status = "done" if answered and not report.get("stopped") else "failed"
    ok_answers = [a for a in answers if not a.get("error")]
    return Results(
        turns=list(turns.values()),
        verdicts=rows,
        llm=convert.pick_llm(ok_answers),
        status=status,
    )


def fail_reason(e: Exception) -> str:
    """judge_run.config.fail_reason에 적는 짧은 이유. 에러 원문은 접속 정보가 섞일 수 있어 안 넣는다."""
    if isinstance(e, convert.BotEnvNotAllowed):
        return "bot_config_env_not_allowed"  # 값은 어디에도 안 남김
    if isinstance(e, convert.BotNotConnectable):
        return "bot_not_connectable"
    return f"error: {type(e).__name__}"


def evaluate(
    run_id: int,
    store: Store,
    engine: Engine,
    *,
    workdir: Path | None = None,
) -> str | None:
    """평가 하나를 돌리고 마지막 상태(done · failed)를 돌려준다. 돌릴 게 없으면 None."""
    job = store.start(run_id)
    if job is None:
        log.info("run %s: 대기 중인 평가가 아님, 건너뜀", run_id)
        return None
    try:
        b = job.bot
        bot = convert.bot_to_engine(
            b["name"], b["version"], b.get("endpoint"), b.get("config")
        )
        questions = [convert.question_to_engine(q) for q in job.questions]
        with tempfile.TemporaryDirectory(dir=workdir) as d:
            out = Path(d)
            report = engine(bot, questions, out, question_set=job.question_set_name)
            answers = read_jsonl(out / "answers.jsonl")
            verdicts = read_jsonl(out / "verdicts.jsonl")
        results = build_results(job, answers, verdicts, report or {})
        store.save(job, results)
    except Exception as e:
        reason = fail_reason(e)
        log.warning("run %s 평가 실패: %s", run_id, reason)
        try:
            store.fail(run_id, reason)
        except Exception as e2:
            log.warning("run %s 실패 상태 저장도 실패: %s", run_id, type(e2).__name__)
        return "failed"
    if results.status == "failed":
        log.warning(
            "run %s: 봇이 답하지 못했거나 중간에 멈춤 (받은 답 %d개는 저장)",
            run_id,
            len(results.turns),
        )
    return results.status
