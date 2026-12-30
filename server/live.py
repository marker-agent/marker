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
from pathlib import Path
from typing import Protocol

import psycopg

from server import convert, documents

log = logging.getLogger(__name__)

NOT_SAVED = "results_not_saved"
FINAL_RETRY_SEC = (1, 5, 15)  # 시험이 끝난 뒤 다시 저장하기 전에 기다리는 시간


class DocumentFileMissing(Exception):
    """평가가 쓰는 문서의 원본 파일이 서버에 없음."""


class LiveStore(Protocol):
    # 둘 다 평가가 이미 끝났거나 지워졌으면 False (더 저장하지 않는다)
    def save_result(self, job, result: dict, progress: dict) -> bool: ...
    def exclude(self, job, code: str, reason: str) -> bool: ...


class Saver:
    """on_result로 넘기는 함수. 에러를 밖으로 내지 않는다."""

    def __init__(self, job, store: LiveStore):
        self.job, self.store = job, store
        self.progress = {"done": 0, "total": 0, "totalFixed": False}
        self.answered = 0  # 봇이 답한 질문 수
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
        self.pending.append(event)
        self.flush()

    def _note(self, event: dict) -> None:
        p = event.get("progress") or {}
        if p.get("done", 0) >= self.progress["done"]:
            self.progress = {k: p.get(k, v) for k, v in self.progress.items()}
        if (event.get("answer") or {}).get("answer") is not None:
            self.answered += 1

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
        if event["event"] == "excluded":
            return self.store.exclude(
                self.job, str(event["questionId"]), str(event.get("reason") or "")
            )
        return self.store.save_result(self.job, event, self.progress)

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


def how_it_ended(metrics: dict, answered: int) -> tuple[str, dict]:
    """cycle이 끝까지 돌아온 뒤의 상태와 이유: (done | failed, judge_run.config에 더할 칸).

    metrics.progress의 첫 줄이 본 시험이다. graded에는 봇 오류로 못 채점한 문항이 빠져서,
    수가 모자란 것만으로는 멈춘 것으로 보지 않고 why(멈춘 이유)를 본다. why 원문은 저장하지 않는다.
    - 예산이 떨어져 멈춤 → done이지만 덜 끝났다는 이유를 남긴다
    - 다른 이유로 멈춤 · 봇이 하나도 답하지 못함 → failed
    """
    if not answered:
        return "failed", {"fail_reason": "bot_no_answer"}
    main = (metrics.get("progress") or [{}])[0]
    why = main.get("why") or ""
    if why.startswith("예산 소진"):
        return "done", {
            "incomplete": {
                "reason": "budget_exceeded",
                "planned": main.get("planned"),
                "graded": main.get("graded"),
            }
        }
    if why:
        return "failed", {"fail_reason": "stopped_midway"}
    return "done", {}
