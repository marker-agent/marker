"""MARKER를 코드로 부르는 API (Code Mode, 12/21).

Claude Code · Codex처럼 코드를 실행할 수 있는 호스트는 MCP 도구를 하나씩 부르는 대신 이 API로 짧은 스크립트를 짜면 된다.
반복 · 거르기 · 묶기를 코드로 하니 문항 100개 리포트를 대화에 통째로 붓지 않아도 된다.
MCP(mcp_server.py)는 코드를 못 돌리는 채팅형 호스트용으로 그대로 둔다. 둘 다 같은 Runtime을 쓴다.

    from agentic.api import Marker

    m = Marker("runs")
    run = m.explore("connect/bots/v-numeric-01.json", "../data/rag-dec2026/public/pdfs",
                    seeds="seeds.jsonl", max_questions=10, max_usd=0.5)      # 끝날 때까지 기다림
    for i in run.wrong():                                                   # 틀린 문항만
        e = run.explain(i["qid"])
        print(i["qid"], e["verdict"], e["cause"], e["evidence"][:80])

지키는 것: 채점은 이 API로도 못 바꾼다 (Harness 고정). 예산(질문 수 · 돈)은 Runtime이 지킨다.
봇 키 · 헤더는 결과에 안 남는다.
"""

from __future__ import annotations

import json
from pathlib import Path

from agentic.report import BAD, explain
from agentic.runtime import Runtime
from agentic.state import Budget


def _load(x):
    """경로(JSON · JSONL)면 읽고, 이미 dict · list면 그대로."""
    if not isinstance(x, (str, Path)):
        return x
    p = Path(x)
    if p.suffix == ".jsonl":
        return [
            json.loads(s)
            for s in p.read_text(encoding="utf-8").splitlines()
            if s.strip()
        ]
    return json.loads(p.read_text(encoding="utf-8"))


class Run:
    """실행 하나. 상태는 파일(runs/<id>/)에서 그때그때 읽는다."""

    def __init__(self, rt: Runtime, run_id: str):
        self.rt, self.id = rt, run_id

    def __repr__(self):
        return f"Run({self.id!r}, {self.status()['status']!r})"

    def wait(self, timeout: float | None = None) -> Run:
        t = self.rt.threads.get(self.id)
        if t is not None:
            t.join(timeout)
        return self

    def status(self) -> dict:
        return self.rt.status(self.id)

    def report(self) -> dict:
        """전체 리포트 (약점별 원문 근거 · Agent 판단 기록 포함). report.json에도 저장."""
        return self.rt.report(self.id)

    def items(
        self, origin: str | None = None, verdict: str | None = None
    ) -> list[dict]:
        """문항 목록 (질문 · 봇 답 · 판정 · 의도한 답). origin = seed · boundary · exception · …"""
        out = self.rt.store.load(self.id)["items"]
        if origin:
            out = [i for i in out if i["origin"] == origin]
        if verdict:
            out = [i for i in out if (i["verdict"] or {}).get("verdict") == verdict]
        return out

    def wrong(self) -> list[dict]:
        """틀린 문항 (부분 · 모순 · 지어냄 · 놓침)."""
        return [i for i in self.items() if (i["verdict"] or {}).get("verdict") in BAD]

    def explain(self, qid: str) -> dict:
        return explain(self.rt.store.load(self.id), qid)

    def events(self, kind: str | None = None) -> list[dict]:
        """Agent 기록 (decide · probes(버린 · 검증 탈락 질문 포함) · graded …)."""
        ev = self.rt.store.events(self.id)
        return [e for e in ev if e["kind"] == kind] if kind else ev

    def suite(self) -> dict:
        return self.rt.suite(self.id)

    def compare(self, before: Run | str) -> dict:
        """같은 시험지의 이전 실행과 비교: 해결 · 유지 · 새로 틀림."""
        b = before.id if isinstance(before, Run) else before
        return self.rt.compare(b, self.id)

    def files(self) -> dict:
        return self.rt.paths(self.id)


class Marker:
    """MARKER 한 묶음 (실행 폴더 하나). Runtime 인자는 그대로 넘긴다 (테스트에선 가짜 LLM · 문서)."""

    def __init__(self, runs: str | Path = "runs", **runtime_kwargs):
        self.rt = Runtime(runs, **runtime_kwargs)

    def inspect(self, docs: str) -> dict:
        """문서 · 쪽 · 표 수, OCR로 읽은 쪽, 그래도 못 읽은 쪽."""
        return self.rt.inspect(docs)

    def suggest_personas(self, docs: str, n: int = 4, per_doc: bool = False) -> dict:
        """문서를 보고 페르소나 후보 n명 (LLM 한 번, per_doc면 문서마다). 사용자 확인 뒤 explore(personas=...)에."""
        return self.rt.suggest_personas(docs, n, per_doc=per_doc)

    def explore(
        self,
        bot,
        docs: str,
        seeds=None,
        max_questions: int = 20,
        max_usd: float = 1.0,
        max_steps: int = 30,
        wait: bool = True,
        personas=None,
    ) -> Run:
        """자율 탐색. bot · seeds · personas는 경로나 dict · list. wait=False면 바로 돌려주고 run.wait()로 기다림.
        personas: [{"name", "role", "weight"}] — 모르면 suggest_personas(docs)로 후보를 보고 고르기. 일반인은 늘 섞임."""
        rid = self.rt.start(
            "explore",
            _load(bot),
            docs,
            seeds=_load(seeds) if seeds else [],
            budget=Budget(max_questions, max_steps, max_usd),
            personas=_load(personas) if isinstance(personas, (str, Path)) else personas,
        )
        run = Run(self.rt, rid)
        return run.wait() if wait else run

    def regression(
        self, bot, docs: str, suite, max_usd: float = 1.0, wait: bool = True
    ) -> Run:
        """고정 시험지 실행 (Explore가 만든 suite.json 등)."""
        s = _load(suite)
        rid = self.rt.start(
            "regression",
            _load(bot),
            docs,
            suite=s,
            budget=Budget(len(s["questions"]), 0, max_usd),
        )
        run = Run(self.rt, rid)
        return run.wait() if wait else run

    def run(self, run_id: str) -> Run:
        """예전 실행 다시 열기."""
        self.rt.store.load(run_id)  # 없으면 FileNotFoundError
        return Run(self.rt, run_id)

    def runs(self) -> list[str]:
        return self.rt.store.list()
