"""평가 하나를 끝까지: DB에서 봇 · 질문 읽기 → 엔진(agent/) 실행 → 결과를 DB에 저장.

작업자(RQ)가 server/tasks.py의 run_evaluation으로 부른다. 엔진은 DB를 모르니(docs/architecture.md) 저장은 여기서 한다.
테스트하기 쉽게 DB 일(store)과 엔진(engine)을 밖에서 넣는다.

상태: run · judge_run 둘 다 queued → running → done | failed | stopped
- 엔진이 끝까지 돌고 봇이 한 번이라도 답했으면 done
- 봇이 하나도 답하지 못했거나 중간에 멈췄으면, 받은 답까지는 저장하고 failed
- 그 밖의 에러면 아무것도 저장하지 않고 failed. 에러 원문은 접속 정보가 섞일 수 있어 로그에 종류만 남긴다
  (실패 이유는 judge_run.config.fail_reason에 짧게)
- 시험지 없이 시작한 평가(job.agent)는 MARKER 에이전트가 출제부터 하고, 질문 하나가 끝날 때마다
  저장한다 (server/live.py). 중간에 실패해도 그때까지 저장한 것은 남는다.
  사용자가 멈췄거나 시간 제한(live.TIME_LIMIT)에 걸리면 stopped (이유는 config.stop_reason)
- 엔진을 부르기 전에 봇 설정의 ${이름}이 모두 BOT_로 시작하는지 본다 (convert.check_env_names).
  API에서 이미 막지만, 큐에 들어간 뒤 봇 설정이 바뀌었을 수도 있어서 작업자도 다시 본다
"""

from __future__ import annotations

import json
import logging
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Protocol

from server import convert, live

log = logging.getLogger(__name__)


@dataclass
class Job:
    """작업자가 DB에서 읽어 온 평가 하나."""

    run_id: int
    judge_run_id: int
    bot: dict  # DB bot 줄: name, version, endpoint, config
    questions: list[dict]  # DB question 줄: id, code, type, text, expected_answer, …
    question_set_name: str
    question_set_id: int | None = None
    agent: bool = False  # 시험지 없이 시작함: 에이전트가 출제부터
    documents: list[dict] = field(default_factory=list)  # agent일 때: id, filename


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
    def save_result(self, job: Job, result: dict, info: dict) -> bool: ...
    def exclude(self, job: Job, code: str, reason: str, info: dict) -> bool: ...
    def stop_requested(self, job: Job) -> bool: ...
    def finish(self, job: Job, status: str, info: dict) -> None: ...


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
    if isinstance(e, live.DocumentFileMissing):
        return "file_missing"
    if (
        type(e).__name__ == "BudgetExceeded"
    ):  # agentic.llm (서버는 에이전트를 미리 안 읽음)
        return "budget_exceeded"
    return f"error: {type(e).__name__}"


def evaluate(
    run_id: int,
    store: Store,
    engine: Engine,
    *,
    agent: Engine | None = None,
    workdir: Path | None = None,
) -> str | None:
    """평가 하나를 돌리고 마지막 상태(done · failed · stopped)를 돌려준다. 돌릴 게 없으면 None."""
    job = store.start(run_id)
    if job is None:
        log.info("run %s: 대기 중인 평가가 아님, 건너뜀", run_id)
        return None
    if job.agent:
        return evaluate_agent(job, store, agent, workdir=workdir)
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


def evaluate_agent(
    job: Job,
    store: Store,
    agent: Engine,
    *,
    workdir: Path | None = None,
    sleep=time.sleep,
) -> str:
    """에이전트 평가 하나. 결과는 Saver가 질문마다 저장하고, 여기서는 마지막 상태 · 비용을 적는다."""
    saver = live.Saver(job, store)
    should_stop = live.StopCheck(job, store)
    status, info, cost = "failed", {}, None
    try:
        b = job.bot
        bot = convert.bot_to_engine(
            b["name"], b["version"], b.get("endpoint"), b.get("config")
        )
        with tempfile.TemporaryDirectory(dir=workdir) as d:
            docs = Path(d) / "docs"
            live.place_documents(job.documents, docs)
            metrics = agent(bot, docs, Path(d), saver, should_stop)
        cost = (metrics.get("cost") or {}).get("total")
        status, info = live.how_it_ended(metrics, saver.answered)
    except Exception as e:
        cost = getattr(e, "cost_usd", None)  # 에이전트가 그때까지 쓴 돈을 적어 줌
        # agentic.llm.CycleStopped: should_stop이 True라 멈춤 (서버는 에이전트를 미리 안 읽음)
        if type(e).__name__ == "CycleStopped":
            status, info = "stopped", {"stop_reason": should_stop.reason}
        else:
            info = {"fail_reason": fail_reason(e)}

    lost = saver.flush_final(sleep)
    if lost:
        status = "failed"
        info = {**info, "fail_reason": live.NOT_SAVED, "save_failed": lost}
    if cost is None:
        cost = saver.cost
    if cost is not None:
        info["cost_usd"] = cost
    # 끝까지 물었으면 물은 수가 곧 전체다 (탐색은 최대 수보다 적게 끝날 수 있음)
    short = (info.get("incomplete") or {}).get("reason") == "budget_exceeded"
    asked_all = status == "done" and not short
    total = saver.progress["done"] if asked_all else saver.progress["total"]
    info["progress"] = {**saver.progress, "total": total, "totalFixed": True}
    if status == "failed":
        log.warning("run %s 평가 실패: %s", job.run_id, info["fail_reason"])
    try:
        store.finish(job, status, info)
    except Exception as e:
        # 여기서도 못 적으면 running으로 남고, 나중에 stale_running으로 정리된다
        log.warning("run %s 끝난 상태 저장 실패: %s", job.run_id, type(e).__name__)
        return "failed"
    return status
