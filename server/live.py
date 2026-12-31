"""질문 하나가 끝날 때마다 저장하기. MARKER 에이전트가 on_result로 부르는 함수가 여기 있다.

모양은 docs/data-format.md "에이전트가 보내는 결과 (실시간)". 약속:
- 함수가 끝나야 다음 질문으로 가니 저장만 하고 바로 돌아간다.
- 함수가 에러를 내도 에이전트는 모르고 계속하니, 저장 실패는 여기서 기억한다.
  다음 결과가 올 때와 시험이 끝났을 때 다시 저장하고, 그래도 안 되면 평가를 failed로 끝낸다.
- 같은 결과가 두 번 와도 한 번만 저장한다 (DB의 UNIQUE).
"""

from __future__ import annotations

import logging
import re
import shutil
import time
from datetime import timedelta
from pathlib import Path
from typing import Protocol

import psycopg

from server import convert, documents
from server.report import MAIN_STAGE

log = logging.getLogger(__name__)

NOT_SAVED = "results_not_saved"
FINAL_RETRY_SEC = (1, 5, 15)  # 시험이 끝난 뒤 다시 저장하기 전에 기다리는 시간
# 에이전트 평가 하나의 시간 제한. 넘으면 StopCheck가 멈춘다. worker.EVALUATION_TIMEOUT은 그 뒤의 안전장치
TIME_LIMIT = timedelta(hours=2)
STOP_CHECK_SEC = 3  # 사용자가 멈췄는지 DB에 다시 물어보는 간격
# 본 시험 뒤 단계: 결과의 stage 앞부분 → metrics.progress의 이름 앞부분 ("추가 질문 1바퀴"처럼 뒤가 붙음).
# 감사는 결과를 보내지 않는다. 여기 있는 이름만 밖으로 내보낸다
LATER_STAGES = {
    "robust": "강건성",
    "followup": "추가 질문",
    "explore": "탐색",
    "audit": "감사",
}


class DocumentFileMissing(Exception):
    """평가가 쓰는 문서의 원본 파일이 서버에 없음."""


class LiveStore(Protocol):
    # 둘 다 평가가 이미 끝났거나 지워졌으면 False (더 저장하지 않는다)
    # info: judge_run.config에 같이 적을 진행 · 비용
    def save_result(self, job, result: dict, info: dict) -> bool: ...
    def exclude(self, job, code: str, reason: str, info: dict) -> bool: ...
    def stop_requested(self, job) -> bool: ...


class Saver:
    """on_result로 넘기는 함수. 에러를 밖으로 내지 않는다."""

    def __init__(self, job, store: LiveStore):
        self.job, self.store = job, store
        self.progress = {"done": 0, "total": 0, "totalFixed": False}
        self.cost: float | None = None  # 지금까지 쓴 돈 (합으로 오니 마지막 값만)
        # 본 시험 질문 번호 → no_answer(봇 오류) · judge_failed(MARKER가 채점 못 함) · judged
        self.exam: dict[str, str] = {}
        self.stages: set[str] = set()  # 결과가 하나라도 온 단계
        self.pending: list[dict] = []  # 아직 저장 못 한 것 (온 순서)
        self.closed = False

    def __call__(self, event: dict) -> None:
        if self.closed:
            return
        if event.get("event") == "result":
            self._note(event)
        elif event.get("event") != "excluded":
            log.warning("run %s: 모르는 신호는 건너뜀", self.job.run_id)
            return
        if event.get("costUsd") is not None:
            self.cost = event["costUsd"]
        self.pending.append(event)
        self.flush()

    def _note(self, event: dict) -> None:
        p = event.get("progress") or {}
        if p.get("done", 0) >= self.progress["done"]:
            self.progress = {k: p.get(k, v) for k, v in self.progress.items()}
        stage = event.get("stage") or MAIN_STAGE
        self.stages.add(stage)
        if stage == MAIN_STAGE:
            # 되물음을 가리다 실패하면 답이 비어도 judge_failed라서 답이 아니라 flags를 본다
            v = event.get("verdict") or {}
            state = "judged"
            if v.get("verdict") is None:
                state = "judge_failed"
            elif "no_answer" in (v.get("flags") or []):
                state = "no_answer"
            # 같은 질문이 또 오면 저장과 같이 먼저 온 것을 쓴다
            self.exam.setdefault(str((event.get("question") or {}).get("id")), state)

    def flush(self) -> None:
        """밀린 것까지 순서대로 저장한다. 못 한 것은 pending에 남는다."""
        left = []
        for i, event in enumerate(self.pending):
            try:
                if not self._save(event):
                    log.warning(
                        "run %s: 이미 끝났거나 지워진 평가라 저장을 멈춤",
                        self.job.run_id,
                    )
                    self.closed, left = True, []
                    break
            except (
                psycopg.OperationalError
            ) as e:  # DB에 못 붙음: 나머지도 안 되니 다음에
                self._warn(e)
                left += self.pending[i:]
                break
            except Exception as e:
                self._warn(e)
                left.append(event)
        self.pending = left

    def _save(self, event: dict) -> bool:
        event = convert.without_nul(event)
        info = {"progress": self.progress}
        if self.cost is not None:  # 작업자가 죽어도 여기까지 쓴 돈은 남게
            info["cost_usd"] = self.cost
        if event["event"] == "excluded":
            return self.store.exclude(
                self.job, str(event["questionId"]), str(event.get("reason") or ""), info
            )
        return self.store.save_result(self.job, event, info)

    def _warn(self, e: Exception) -> None:
        # 에러 원문에는 접속 정보 · 답 내용이 섞일 수 있어 종류만 남긴다
        log.warning("run %s 결과 저장 실패: %s", self.job.run_id, type(e).__name__)

    def flush_final(self, sleep=time.sleep) -> int:
        """시험이 끝난 뒤 마지막으로 다시 저장한다. 끝내 저장 못 한 수를 돌려준다."""
        for sec in FINAL_RETRY_SEC:
            if not self.pending:
                break
            sleep(sec)
            self.flush()
        return len(self.pending)


class StopCheck:
    """should_stop으로 넘기는 함수. 한 번 True가 되면 계속 True이고, 이유는 reason에 남는다.

    질문 · LLM을 부르기 전마다 불리니 시계만 보고, DB는 STOP_CHECK_SEC마다 한 번만 본다.
    DB를 못 보면 멈추지 않는다 (시간 제한은 DB 없이도 걸린다).
    """

    def __init__(self, job, store: LiveStore, clock=time.monotonic):
        self.job, self.store, self._clock = job, store, clock
        self.reason: str | None = None  # user · time_limit
        self._deadline = clock() + TIME_LIMIT.total_seconds()
        self._next = 0.0

    def __call__(self) -> bool:
        if self.reason is None:
            now = self._clock()
            if now >= self._deadline:
                self.reason = "time_limit"
            elif now >= self._next:
                self._next = now + STOP_CHECK_SEC  # 여러 스레드가 같이 묻지 않게 먼저
                if self._asked():
                    self.reason = "user"
                self._next = self._clock() + STOP_CHECK_SEC
        return self.reason is not None

    def _asked(self) -> bool:
        try:
            return self.store.stop_requested(self.job)
        except Exception as e:
            log.warning("run %s 멈춤 확인 실패: %s", self.job.run_id, type(e).__name__)
            return False


def place_documents(docs: list[dict], folder: Path) -> None:
    """평가가 쓰는 원본 PDF를 에이전트가 읽을 폴더에 넣는다.

    에이전트는 파일 이름의 첫 빈칸 앞을 문서 번호로 쓴다. `doc12 약관.pdf`로 넣어 두면
    결과의 `doc12`에서 document.id를 바로 알 수 있다.
    """
    folder.mkdir(parents=True, exist_ok=True)
    for d in docs:
        stem = re.sub(r'[\\/:*?"<>|\s\x00-\x1f]+', " ", Path(d["filename"]).stem)
        # 파일 이름은 255바이트까지라 한글 60자로 자른다
        name = f"doc{d['id']} {stem[:60].strip(' .')}".strip() + ".pdf"
        try:
            shutil.copyfile(documents.file_path(d["id"]), folder / name)
        except FileNotFoundError:
            raise DocumentFileMissing from None


def _skipped_stages(stages: list[dict], seen: set[str]) -> list[str]:
    """본 시험 뒤에 아예 못 한 단계 (LATER_STAGES의 순서 · 이름).

    못 한 단계는 why가 있고 graded가 비었거나(에러) 0이다(첫 질문 전에 멈춤). 결과가 하나라도 온 단계는
    예산으로 일부만 했거나 추가 질문의 약점 하나만 실패한 것이라 넣지 않는다.
    """
    out = []
    for code, name in LATER_STAGES.items():
        failed = any(
            (s.get("stage") or "").startswith(name)
            and s.get("why")
            and not s.get("graded")
            for s in stages
        )
        if failed and not any(s.startswith(code) for s in seen):
            out.append(code)
    return out


def how_it_ended(metrics: dict, saver: Saver) -> tuple[str, dict]:
    """cycle이 끝까지 돌아온 뒤의 상태와 이유: (done | failed, judge_run.config에 더할 칸).

    metrics.progress의 첫 줄이 본 시험이다. graded는 점수를 매긴 문항 수(봇 오류는 오답이라 들어가고
    채점 실패는 빠짐)라서, 수가 모자란 것만으로는 멈춘 것으로 보지 않고 why(멈춘 이유)를 본다.
    why 원문에는 비밀값이 섞일 수 있어 저장하지 않는다.
    - 봇이 하나도 답하지 못함 · 예산이 아닌 이유로 멈춤 · 봇이 한 답을 하나도 채점하지 못함 → failed
    - 그 밖에 덜 한 것(예산 · 감사 · 일부 채점 실패 · 못 한 단계)은 done이지만 incomplete에 남긴다.
      reason은 그중 앞의 것 하나다 (docs/api.md "진행 상태")
    """
    exam = list(saver.exam.values())
    stages = metrics.get("progress") or [{}]
    main = stages[0]
    why = main.get("why") or ""
    exam_short = why.startswith("예산 소진")
    if exam and all(s == "no_answer" for s in exam):
        return "failed", {"fail_reason": "bot_no_answer"}
    if why and not exam_short:
        return "failed", {"fail_reason": "stopped_midway"}
    if not exam:
        reason = "budget_exceeded" if exam_short else "bot_no_answer"
        return "failed", {"fail_reason": reason}
    judge_failed = exam.count("judge_failed")
    if judge_failed and "judged" not in exam:  # 봇 오류만으로 0점처럼 보이지 않게
        return "failed", {"fail_reason": "judge_failed"}

    audit_skipped = any(
        s.get("stage") == "감사" and (s.get("why") or "").startswith("BudgetExceeded")
        for s in stages
    )
    skipped = _skipped_stages(stages[1:], saver.stages)
    reasons = {
        "budget_exceeded": exam_short,
        "audit_budget_exceeded": audit_skipped,
        "judge_failed": judge_failed,
        "stage_skipped": skipped,
    }
    reason = next((r for r, yes in reasons.items() if yes), None)
    if reason is None:
        return "done", {}
    return "done", {
        "incomplete": {
            "reason": reason,
            "planned": main.get("planned"),
            "graded": main.get("graded"),
            "auditSkipped": audit_skipped,
            "judgeFailed": judge_failed,
            "skippedStages": skipped,
        }
    }
