"""부품 조립 + 백그라운드 실행 (CLI · MCP가 같이 씀).

    rt = Runtime(runs_dir="runs")
    rt.load_docs("docs/공공")                 # PDF 폴더 → Library (문서마다 한 번)
    run_id = rt.start("explore", bot_cfg, "docs/공공", seeds=[...], budget=Budget(...))
    rt.status(run_id) / rt.report(run_id) / rt.explain(run_id, qid) / rt.compare(a, b)

모델: 기본 gpt-5.4-mini low (12/14 심판 모델 결정). 같은 입력은 CachedChat으로 다시 부르지 않음.
Jev: JEV_API_KEY가 있고 use_jev=True면 Planner의 빠른 결정에 씀. 없으면 LLM만.
"""

from __future__ import annotations

import threading
from dataclasses import asdict
from pathlib import Path

from marker_agent.llm import Meter, Metered
from marker_agent.rag import Library
from marker_agent.report import build_report, compare, explain
from marker_agent.state import Budget, RunState, Store, new_run_id

MODEL, EFFORT = "gpt-5.4-mini", "low"


def default_chat(cache: Path):
    from judge.llm import CachedChat, OpenAIChat

    return CachedChat(
        OpenAIChat(MODEL, temperature=None, reasoning_effort=EFFORT, timeout=120.0),
        cache,
    )


def read_docs(path: str | Path) -> list[dict]:
    from evidence.reader import read_pdf

    p = Path(path)
    files = sorted(p.glob("*.pdf")) if p.is_dir() else [p]
    if not files:
        raise FileNotFoundError(f"PDF가 없어요: {p}")
    return [pg for f in files for pg in read_pdf(f, doc_id=f.stem.split(" ")[0])]


class Runtime:
    def __init__(
        self,
        runs_dir: str | Path = "runs",
        chat_factory=None,
        embedder=None,
        use_jev: bool = False,
        page_reader=read_docs,
    ):
        self.store = Store(runs_dir)
        self.chat_factory = chat_factory or (
            lambda: default_chat(Path(runs_dir) / "_llm_cache.jsonl")
        )
        self._chat = None
        self.embedder = embedder
        self.use_jev = use_jev
        self.page_reader = page_reader
        self.libraries: dict[str, Library] = {}
        self.runners: dict[str, object] = {}
        self.threads: dict[str, threading.Thread] = {}

    @property
    def chat(self):
        if self._chat is None:
            self._chat = self.chat_factory()
        return self._chat

    def load_docs(self, docs: str) -> Library:
        if docs not in self.libraries:
            self.libraries[docs] = Library(
                self.page_reader(docs),
                embedder=self.embedder,
                chat=None,  # LLM은 실행을 시작할 때(build) 붙임: 문서 확인만 할 땐 키가 없어도 됨
            )
        return self.libraries[docs]

    def inspect(self, docs: str) -> dict:
        lib = self.load_docs(docs)
        unread = [
            {
                "doc": p["doc_id"],
                "page": p["page"],
                "why": (p.get("scan") or {}).get("reason") or ["그림 많음"],
            }
            for p in lib.pages
            if (p.get("scan") or {}).get("needs_ocr")
            or (p.get("scan") or {}).get("image_rich")
        ]
        docs_ = sorted({p["doc_id"] for p in lib.pages})
        return {
            "documents": docs_,
            "pages": len(lib.pages),
            "tables": sum(bool((p.get("scan") or {}).get("tables")) for p in lib.pages),
            "unreadPages": unread[:200],
            "unreadCount": len(unread),
        }

    def build(self, bot: dict, docs: str, budget: Budget):
        from connect.clarify import LLMClassifier

        from marker_agent.agent import Runner
        from marker_agent.harness import Harness
        from marker_agent.planner import Planner

        meter = Meter(max_usd=budget.max_usd)
        lib = self.load_docs(docs)
        lib.chat = Metered(self.chat, meter, "rewrite")
        harness = Harness(
            lib,
            Metered(self.chat, meter, "judge.direct"),
            Metered(self.chat, meter, "judge.expected"),
        )
        decider = None
        if self.use_jev:
            from marker_agent.jev import JevDecider

            decider = JevDecider()
        planner = Planner(Metered(self.chat, meter, "planner"), decider=decider)
        classify = LLMClassifier(Metered(self.chat, meter, "clarify"))
        return Runner(
            bot,
            lib,
            harness,
            planner,
            Metered(self.chat, meter, "probe"),
            classify,
            self.store,
            meter,
        )

    def start(
        self,
        mode: str,
        bot: dict,
        docs: str,
        seeds=None,
        suite=None,
        budget: Budget | None = None,
        background: bool = True,
    ) -> str:
        budget = budget or Budget()
        st = RunState(new_run_id(mode[:3]), mode, bot, budget)
        self.store.save(st)
        runner = self.build(bot, docs, budget)
        self.runners[st.run_id] = runner

        def go():
            if mode == "explore":
                runner.explore(st, seeds or [])
            else:
                runner.regression(st, suite)

        if background:
            t = threading.Thread(target=go, daemon=True)
            self.threads[st.run_id] = t
            t.start()
        else:
            go()
        return st.run_id

    def stop(self, run_id: str):
        r = self.runners.get(run_id)
        if r:
            r.stop_requested = True

    def status(self, run_id: str) -> dict:
        st = self.store.load(run_id)
        b = st["budget"]
        return {
            "runId": run_id,
            "mode": st["mode"],
            "status": st["status"],
            "asked": len(st["items"]),
            "maxQuestions": b["max_questions"],
            "wrong": sum(
                i["verdict"].get("verdict")
                in {"partial", "contradiction", "hallucination", "missed"}
                for i in st["items"]
                if i["verdict"]
            ),
            "findings": len(st["findings"]),
            "steps": len(st["steps"]),
            "cost": st.get("usage", {}),
            "error": st.get("error", ""),
        }

    def report(self, run_id: str) -> dict:
        rep = build_report(self.store.load(run_id))
        self.store.write(run_id, "report.json", rep)
        return rep

    def explain(self, run_id: str, qid: str) -> dict:
        return explain(self.store.load(run_id), qid)

    def compare(self, before: str, after: str) -> dict:
        return compare(self.store.load(before), self.store.load(after))

    def suite(self, run_id: str) -> dict:
        import json

        return json.loads(
            (self.store.root / run_id / "suite.json").read_text(encoding="utf-8")
        )


__all__ = ["Runtime", "Budget", "asdict"]
