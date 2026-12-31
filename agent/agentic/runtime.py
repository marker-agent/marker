"""부품 조립 + 백그라운드 실행 (CLI · MCP가 같이 씀).

    rt = Runtime(runs_dir="runs")
    rt.load_docs("docs/공공")                 # PDF 폴더 → Library (문서마다 한 번)
    run_id = rt.start("explore", bot_cfg, "docs/공공", seeds=[...], budget=Budget(...))
    rt.status(run_id) / rt.report(run_id) / rt.explain(run_id, qid) / rt.compare(a, b)

모델: 기본 gpt-5.4-mini low (12/14 심판 모델 결정). 같은 입력은 CachedChat으로 다시 부르지 않음.
Jev: JEV_API_KEY가 있고 use_jev=True면 Planner의 빠른 결정에 씀. 없으면 LLM만.
"""

from __future__ import annotations

import copy
import functools
import json
import threading
from contextlib import contextmanager
from dataclasses import asdict
from pathlib import Path

from evidence.embed import SentenceEmbedder
from evidence.index import chunk_id

from agentic.llm import (
    BudgetExceeded,
    CycleStopped,
    Ledger,
    Meter,
    Metered,
    Stopped,
    price,
)
from agentic.personas import GENERAL, normalize
from agentic.personas import suggest as suggest_personas
from agentic.rag import Library
from agentic.report import build_report, compare, explain
from agentic.state import Budget, RunState, Store, new_run_id

MODEL, EFFORT = "gpt-5.4-mini", "low"
# 출제 v1.3 다시 풀기는 출제와 다른 · 더 강한 모델 (12/24 다시 풀기 비교: 같은 mini는 출제자 오답을 따라 함)
RECHECK_MODEL, RECHECK_EFFORT = "gpt-6.2-sol", "medium"


def default_chat(cache: Path, model: str = MODEL, effort: str = EFFORT):
    from judge.llm import CachedChat, OpenAIChat

    return CachedChat(
        OpenAIChat(model, temperature=None, reasoning_effort=effort, timeout=180.0),
        cache,
    )


def read_docs(path: str | Path, cache_dir: str | Path | None = None) -> list[dict]:
    """PDF 폴더 → 쪽 목록. 12/13 결정대로 쪽마다 코드가 먼저 가름 (evidence.reader 규칙 v4):
    글자 쪽은 그대로, 표는 PyMuPDF 표 구조화(#185), 그림 · 스캔 쪽만 RapidOCR + gpt-5.4-nano로 읽어 덧붙임(#221).
    OCR · VLM은 느리고(쪽당 ~10초) 돈이 들어서, 같은 파일 · 같은 방식이면 cache_dir에 저장한 결과를 다시 씀."""
    import hashlib
    import json

    from evidence.ocr import available_mode
    from evidence.reader import available_engine, read_pdf

    p = Path(path)
    files = sorted(p.glob("*.pdf")) if p.is_dir() else [p]
    if not files:
        raise FileNotFoundError(f"PDF가 없어요: {p}")
    mode, engine = available_mode(), available_engine()
    out = []
    for f in files:
        doc_id = f.stem.split(" ")[0]
        cache = None
        if cache_dir is not None:
            digest = hashlib.sha256(f.read_bytes()).hexdigest()[:16]
            cache = Path(cache_dir) / f"{doc_id}.{digest}.{engine}.{mode}.json"
            if cache.exists():
                saved = json.loads(cache.read_text(encoding="utf-8"))
                for pg in saved:
                    if pg.get("ocr"):
                        pg["ocr"]["saved"] = True  # 이번에 읽은 게 아님 → 돈 0
                out += saved
                continue
        pages = read_pdf(f, doc_id=doc_id, engine=engine, ocr=mode)
        if cache is not None:
            cache.parent.mkdir(parents=True, exist_ok=True)
            cache.write_text(json.dumps(pages, ensure_ascii=False), encoding="utf-8")
        out += pages
    return out


def vlm_usd(pages: list[dict]) -> float:
    """이번에 그림 · 스캔 쪽을 VLM으로 읽느라 쓴 돈 (저장해 둔 쪽은 0)."""
    from evidence.ocr import VLM_MODEL

    pin, pout = price(VLM_MODEL)
    usd = 0.0
    for p in pages:
        ocr = p.get("ocr") or {}
        used = ((ocr.get("engines") or {}).get("vlm") or {}).get("tokens")
        if used and not ocr.get("saved"):
            usd += (used[0] * pin + used[1] * pout) / 1e6
    return usd


def _tell_cost(cycle):
    """사이클이 끝까지 못 가도 그때까지 쓴 돈을 에러의 cost_usd에 남김. 멈춘 것은 CycleStopped로."""

    @functools.wraps(cycle)
    def run(self, *args, **kw):
        self.ledger = Ledger()
        try:
            return cycle(self, *args, **kw)
        except Stopped:
            e = CycleStopped("멈추라고 해서 끝냄")
            e.cost_usd = self.ledger.usd()
            raise e from None
        except Exception as e:
            e.cost_usd = self.ledger.usd()
            raise

    return run


class Runtime:
    def __init__(
        self,
        runs_dir: str | Path = "runs",
        chat_factory=None,
        embedder=None,
        use_jev: bool = False,
        page_reader=None,
        *,
        use_embed: bool = True,
        device: str | None = None,
        reranker=None,
        jev_grader=None,
    ):
        self.store = Store(runs_dir)
        self.chat_factory = chat_factory or (
            lambda: default_chat(Path(runs_dir) / "_llm_cache.jsonl")
        )
        # 부품마다 다른 모델 (지금은 출제 v1.3 다시 풀기). chat_factory를 바꿔 넣은 테스트에선 같은 chat을 씀
        self.model_chat = (
            (lambda m, e: default_chat(Path(runs_dir) / "_llm_cache.jsonl", m, e))
            if chat_factory is None
            else (lambda m, e: self.chat)
        )
        self._chat = None
        self.embedder = embedder
        if self.embedder is None and use_embed:
            self.embedder = SentenceEmbedder(
                device=device, cache_dir=self.store.root / "_embeddings"
            )
        self.use_jev = use_jev
        self.reranker = reranker  # agentic.rerank.CrossReranker (없으면 혼합 검색만)
        self.jev_grader = jev_grader  # agentic.jevgrade.JevGrader (없으면 LLM 채점만)
        self.page_reader = page_reader or (
            lambda d: read_docs(d, cache_dir=Path(runs_dir) / "_docs")
        )
        self.raw: dict[str, list[dict]] = {}
        # 문서를 읽을 때 VLM에 쓴 돈. 그 문서를 처음 쓰는 실행이 한 번만 셈
        self.unpaid: dict[str, float] = {}
        self.libraries: dict[str, Library] = {}
        self.runners: dict[str, object] = {}
        self.threads: dict[str, threading.Thread] = {}

    @property
    def chat(self):
        if self._chat is None:
            self._chat = self.chat_factory()
        return self._chat

    def run_chat(self):
        """실행 하나가 쓸 chat. 저장한 답은 같이 쓰고 "이번 실행에서 몇 번째 물음인가"(CachedChat.seen)만 새로 셈.
        이어서 세면 같은 프로세스에서 다시 채점할 때 두 번째 물음이 되어 LLM을 또 부름 (12/29 영동 #364 리뷰)."""
        if not hasattr(self.chat, "seen"):
            return self.chat
        one = copy.copy(self.chat)
        one.seen = {}
        return one

    def load_docs(self, docs: str) -> Library:
        if docs not in self.libraries:
            self.raw[docs] = self.page_reader(docs)
            self.unpaid[docs] = vlm_usd(self.raw[docs])
            self.libraries[docs] = Library(
                self.raw[docs],
                embedder=self.embedder,
                reranker=self.reranker,
                chat=None,  # LLM은 실행을 시작할 때(build) 붙임: 문서 확인만 할 땐 키가 없어도 됨
            )
        return self.libraries[docs]

    def inspect(self, docs: str) -> dict:
        """문서 · 쪽 · 표 수 + 그림 · 스캔 쪽을 OCR · VLM으로 읽었는지. 그래도 못 읽은 쪽만 호스트에게 맡김(submit_page_text)."""
        self.load_docs(docs)
        raw = self.raw[docs]
        flagged = [
            p
            for p in raw
            if (p.get("scan") or {}).get("needs_ocr")
            or (p.get("scan") or {}).get("image_rich")
        ]

        def got_text(p):
            eng = (p.get("ocr") or {}).get("engines", {})
            return any((v or {}).get("chars", 0) > 0 for v in eng.values())

        read = [p for p in flagged if got_text(p)]
        still = [
            {
                "doc": p["doc_id"],
                "page": p["page"],
                "why": (p.get("scan") or {}).get("reason") or ["그림 많음"],
                "ocr": p.get("ocr") or {"mode": "off"},
            }
            for p in flagged
            if not got_text(p)
        ]
        engines = sorted(
            {e for p in flagged for e in ((p.get("ocr") or {}).get("engines") or {})}
        )
        return {
            "documents": sorted({p["doc_id"] for p in raw}),
            "pages": len(raw),
            "tables": sum(bool((p.get("scan") or {}).get("tables")) for p in raw),
            "imagePages": len(flagged),
            "readByOcr": len(read),
            "ocrEngines": engines,
            "stillUnread": still[:200],
            "stillUnreadCount": len(still),
            "note": "그림 · 스캔 쪽은 규칙 v4로 골라 OCR · VLM으로 읽어 덧붙였어요. 그래도 비어 있는 쪽(빈 표지 등)만 submit_page_text로 채우면 돼요.",
        }

    def build(self, bot: dict, docs: str, budget: Budget, meter: Meter | None = None):
        from connect.clarify import LLMClassifier

        from agentic.agent import Runner
        from agentic.harness import Harness
        from agentic.planner import Planner

        meter = meter or Meter(max_usd=budget.max_usd)
        lib = self.load_docs(docs)
        if vlm := self.unpaid.pop(docs, 0.0):
            meter.add_usd("docs.vlm", vlm)
        base = self.run_chat()
        lib.chat = Metered(base, meter, "rewrite")
        harness = Harness(
            lib,
            Metered(base, meter, "judge.direct"),
            Metered(base, meter, "judge.expected"),
        )
        harness.chat_intent = Metered(base, meter, "judge.intent")
        decider = None
        if self.use_jev:
            from agentic.jev import JevDecider

            decider = JevDecider()
        planner = Planner(Metered(base, meter, "planner"), decider=decider)
        classify = LLMClassifier(Metered(base, meter, "clarify"))
        runner = Runner(
            bot,
            lib,
            harness,
            planner,
            Metered(base, meter, "probe"),
            classify,
            self.store,
            meter,
        )
        runner.jev = self.jev_grader
        return runner

    def start(
        self,
        mode: str,
        bot: dict,
        docs: str,
        seeds=None,
        suite=None,
        budget: Budget | None = None,
        background: bool = True,
        personas: list | None = None,
        on_result=None,
        meter: Meter | None = None,
    ) -> str:
        """on_result: 질문이 끝날 때마다 부르는 함수 (agentic.results.to_result 모양).
        meter: 한 사이클의 장부에서 받은 돈 계산기 (없으면 budget으로 새로 만듦)."""
        budget = budget or Budget()
        st = RunState(new_run_id(mode[:3]), mode, bot, budget)
        # 페르소나: explore는 받은 목록(+ 일반인), regression은 시험지에 저장된 목록 그대로
        st.personas = normalize(
            personas if personas is not None else (suite or {}).get("personas") or []
        )
        self.store.save(st)
        runner = self.build(bot, docs, budget, meter)
        runner.on_result = on_result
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

    def regrade(self, run_id: str, docs: str, max_usd: float = 1.0) -> str:
        """저장된 실행의 봇 답을 지금 채점기로 다시 채점 → 새 실행 id (봇 · 출제 LLM은 안 부름, 같은 입력은 캐시)."""
        old = self.store.load(run_id)
        budget = Budget(len(old.get("items", [])), 0, max_usd)
        st = RunState(new_run_id("reg"), "regrade", old.get("bot") or {}, budget)
        st.regraded_from = run_id
        self.store.save(st)
        self.build(st.bot, docs, budget).regrade(old, st)
        return st.run_id

    def suggest_personas(self, docs: str, n: int = 4, per_doc: bool = False) -> dict:
        """문서 묶음을 보고 페르소나 후보 (LLM 한 번). 문서마다 앞 · 가운데 쪽을 한 장씩 보여 줌.
        per_doc=True면 문서(파일)마다 따로 n명씩 (문서 하나에 LLM 한 번) → byDoc. 계획표가 그 문서 칸에는
        그 문서의 페르소나 + 일반인만 배정해서, 문서와 안 맞는 사람이 묻는 일을 막는다 (12/23)."""
        lib = self.load_docs(docs)
        by_doc: dict[str, list] = {}
        for p in lib.pages:
            if len(p["text"]) > 200:
                by_doc.setdefault(p["doc_id"], []).append(p)
        if per_doc:
            meter = Meter(max_usd=0.5)
            chat = Metered(self.chat, meter, "persona")
            out = {}
            for doc, ps in sorted(by_doc.items()):
                picks = [ps[0], ps[len(ps) // 3], ps[2 * len(ps) // 3]]
                pages = [
                    lib.get(chunk_id(p)) for p in {id(x): x for x in picks}.values()
                ]
                out[doc] = suggest_personas(chat, pages, n)
            return {
                "byDoc": out,
                "alwaysIncluded": GENERAL,
                "cost": meter.snapshot(),
                "note": "문서마다 후보예요. 사용자 확인 뒤 plan(personas_by_doc=...) · start_explore에 넘기세요. 일반인은 늘 30% 이상 섞여요.",
            }
        pages = []
        for ps in list(by_doc.values())[:6]:
            for p in {id(x): x for x in (ps[0], ps[len(ps) // 2])}.values():
                pages.append(lib.get(chunk_id(p)))
        meter = Meter(max_usd=0.2)
        got = suggest_personas(Metered(self.chat, meter, "persona"), pages, n)
        return {
            "candidates": got,
            "alwaysIncluded": GENERAL,
            "cost": meter.snapshot(),
            "note": "후보예요. 사용자에게 보여 주고 고르거나 고친 목록을 start_explore(personas=...)로 넘기세요. "
            "일반인은 MARKER가 늘 30% 이상 섞어요.",
        }

    def author(self, plan: dict, docs: str, max_usd: float = 1.0) -> dict:
        """출제 계획표 2단계 (agentic.author): 칸마다 출제 · 검증 → {results, exam, key, summary}."""
        from collections import Counter

        from agentic.author import author_cell, to_exam
        from agentic.harness import Harness

        meter = Meter(max_usd=max_usd)
        lib = self.load_docs(docs)
        lib.chat = Metered(self.chat, meter, "rewrite")
        harness = Harness(
            lib,
            Metered(self.chat, meter, "judge.direct"),
            Metered(self.chat, meter, "judge.expected"),
        )
        chat = Metered(self.chat, meter, "author")
        people = {p["name"]: p for p in plan.get("personas") or []}
        for ps in (plan.get("personasByDoc") or {}).values():
            people.update({p["name"]: p for p in ps})
        results = []
        for cell in plan["cells"]:
            try:
                results.append(author_cell(cell, lib, harness, chat, people))
            except BudgetExceeded:
                results.append({"ok": False, "cell": cell, "why": "예산 소진"})
                break
            except Exception as e:  # 칸 하나가 실패해도 나머지는 계속
                results.append(
                    {"ok": False, "cell": cell, "why": f"{type(e).__name__}: {e}"[:200]}
                )
        genre = plan["cells"][0]["doc"].split("-")[0] if plan["cells"] else "Q"
        exam, key = to_exam(results, genre)
        by = Counter(r["cell"]["skill"] for r in results)
        ok = Counter(r["cell"]["skill"] for r in results if r["ok"])
        summary = {
            "planHash": plan.get("hash"),
            "cells": len(plan["cells"]),
            "passed": len(exam),
            "bySkill": {s: {"made": by[s], "passed": ok[s]} for s in by},
            "dropped": [
                {
                    "cell": r["cell"]["cell"],
                    "skill": r["cell"]["skill"],
                    "why": r["why"],
                }
                for r in results
                if not r["ok"]
            ],
            "cost": meter.snapshot(),
        }
        return {"results": results, "exam": exam, "key": key, "summary": summary}

    def author2(self, docs: str, mix: dict | None = None, max_usd: float = 1.0) -> dict:
        """출제 v1.1 (agentic.author2): 문서 전문으로 문서마다 몇 문항 + 다시 풀기 → {results, exam, key, summary}."""
        from agentic.author2 import author_doc

        def run(doc, pages, types, chat):
            return author_doc(doc, pages, types, chat("author"), chat("recheck"))

        return self._author_docs(docs, mix, max_usd, run)

    def author3(
        self,
        docs: str,
        mix: dict | None = None,
        max_usd: float = 1.5,
        recheck_model: str | None = RECHECK_MODEL,
    ) -> dict:
        """출제 v1.3 (agentic.author3): Codex처럼 지점 찾기 → 주변 확인(코드) → 답 먼저 질문 → 검사 · 다시 풀기 → 고치기
        → 최종 처리. 다시 풀기만 recheck_model (None이면 출제와 같은 모델)."""
        from agentic.author3 import author_doc

        everything = self.load_docs(
            docs
        ).pages  # 함정은 등록 문서 전체에서 확인 (봇은 모든 문서를 가짐)
        strong = (
            self.model_chat(recheck_model, RECHECK_EFFORT) if recheck_model else None
        )

        def run(doc, pages, types, chat):
            chats = {k: chat(k) for k in ("find", "write", "fix")}
            chats["recheck"] = chat("recheck", strong)
            return author_doc(doc, pages, types, chats, all_pages=everything)

        got = self._author_docs(docs, mix, max_usd, run)
        got["summary"]["recheckModel"] = recheck_model or MODEL
        return got

    def graph(
        self, docs: str, only: list[str] | None = None, max_usd: float = 1.0
    ) -> dict:
        """문서 그래프 시제품 (agentic.docgraph): 문서마다 절 → 규정 노드 · 관계. → {graphs, summary}."""
        from agentic import docgraph

        meter = Meter(max_usd=max_usd)
        lib = self.load_docs(docs)
        by_doc: dict[str, list[dict]] = {}
        for p in lib.pages:
            if not only or p["doc_id"] in only:
                by_doc.setdefault(p["doc_id"], []).append(p)
        chats = {k: Metered(self.chat, meter, k) for k in ("graph", "link", "chain")}
        graphs, errors = {}, {}
        for doc in sorted(by_doc):
            try:
                graphs[doc] = docgraph.build(doc, by_doc[doc], chats)
            except BudgetExceeded:
                errors[doc] = "예산 소진"
                break
            except Exception as e:  # 문서 하나가 실패해도 나머지는 계속
                errors[doc] = f"{type(e).__name__}: {e}"[:200]
        summary = {
            "docs": {d: docgraph.stats(g) for d, g in graphs.items()},
            "errors": errors,
            "prompts": docgraph.PROMPTS,
            "cost": meter.snapshot(),
        }
        return {"graphs": graphs, "summary": summary}

    def host_vet(
        self,
        docs: str,
        questions: list[dict],
        suite: str = "",
        title: str = "",
        max_usd: float = 0.5,
        recheck_model: str | None = RECHECK_MODEL,
    ) -> dict:
        """호스트(사용자 Agent)가 낸 질문 검증 (agentic.authoring): 코드 검사 → 다시 풀기(MARKER 모델) → '사용'만 suite에 쌓음."""
        from agentic import authoring

        meter = Meter(max_usd=max_usd)
        inner = (
            self.model_chat(recheck_model, RECHECK_EFFORT) if recheck_model else None
        )
        recs = authoring.vet_questions(
            self.load_docs(docs), questions, Metered(inner or self.chat, meter, "vet")
        )
        root = (self.store.root / "suites").resolve()
        path = (
            Path(suite).resolve() if suite else root / f"host-{new_run_id('ste')}.json"
        )
        if root not in path.parents or path.suffix != ".json":
            raise ValueError(f"suite는 {root} 안의 .json만 돼요")
        s = authoring.add_to_suite(path, title, authoring.to_questions(recs))
        return {
            "results": [authoring.brief(r) for r in recs],
            "used": sum(r["disposition"] == "사용" for r in recs),
            "suite": str(path),
            "suiteSize": len(s["questions"]),
            "usd": round(meter.snapshot().get("usd", 0.0), 4),
        }

    def _author_docs(self, docs: str, mix: dict | None, max_usd: float, run) -> dict:
        """문서마다 run(doc, pages, types, chat) → 시험지 · 열쇠 · 요약. chat(부품 이름) = 비용을 부품별로 세는 LLM."""
        from collections import Counter

        from agentic.author2 import DEFAULT_MIX, assign, to_exam

        meter = Meter(max_usd=max_usd)
        lib = self.load_docs(docs)
        by_doc: dict[str, list[dict]] = {}
        for p in lib.pages:
            by_doc.setdefault(p["doc_id"], []).append(p)
        plan = assign(sorted(by_doc), mix or DEFAULT_MIX)

        def chat(part, inner=None):
            return Metered(inner or self.chat, meter, part)

        results = []
        for doc, types in plan.items():
            try:
                results += run(doc, by_doc[doc], types, chat)
            except BudgetExceeded:
                results.append(
                    {
                        "ok": False,
                        "doc": doc,
                        "q": None,
                        "why": "예산 소진",
                        "flags": [],
                    }
                )
                break
            except Exception as e:  # 문서 하나가 실패해도 나머지는 계속
                results.append(
                    {
                        "ok": False,
                        "doc": doc,
                        "q": None,
                        "why": f"{type(e).__name__}: {e}"[:200],
                        "flags": [],
                    }
                )
        genre = sorted(by_doc)[0].split("-")[0] if by_doc else "Q"
        # 출제 v1.3부터 최종 처리가 있으면 시험지에는 '사용'만, '사람 확인'은 review로 (사람이 보고 넣음)
        review = [r for r in results if r.get("disposition") == "사람 확인"]
        exam, key = to_exam([r for r in results if r not in review], genre)
        made = Counter(r["q"]["type"] for r in results if r.get("q"))
        ok = Counter(r["q"]["type"] for r in results if r["ok"])
        summary = {
            "plan": plan,
            "made": sum(made.values()),
            "passed": len(exam),
            "byType": {t: {"made": made[t], "passed": ok[t]} for t in made},
            "flagged": sum(1 for r in results if r["ok"] and r["flags"]),
            "fixed": sum(1 for r in results if r["ok"] and r.get("fixedFrom")),
            "spare": sum(1 for r in results if r.get("spare")),
            # 계획한 유형이 모자라 다른 유형으로 채운 칸 (같은 유형 비교에선 미달)
            "filledFor": [
                {"doc": r["doc"], "planned": r["filledFor"], "got": r["q"]["type"]}
                for r in results
                if r["ok"] and r.get("filledFor")
            ],
            "dropped": [
                {
                    "doc": r["doc"],
                    "type": (r.get("q") or r.get("point") or {}).get("type"),
                    "why": r["why"],
                }
                for r in results
                if not r["ok"] and not r.get("spare")
            ],
            "cost": meter.snapshot(),
        }
        if any("disposition" in r for r in results):
            summary["disposition"] = dict(
                Counter(r["disposition"] for r in results if "disposition" in r)
            )
            summary["tags"] = {
                k: dict(
                    Counter(
                        r["tags"][k] for r in results if r.get("disposition") == "사용"
                    )
                )
                for k in ("hop", "skill", "made")
            }
            summary["review"] = [
                {"doc": r["doc"], "question": r["q"]["question"], "flags": r["flags"]}
                for r in review
            ]
        return {
            "results": results,
            "exam": exam,
            "key": key,
            "review": review,
            "summary": summary,
        }

    @_tell_cost
    def cycle(
        self,
        bot: dict,
        docs: str,
        out_dir: str | Path,
        wiki_path: str | Path | None = None,
        mix: dict | None = None,
        max_usd: float = 3.0,
        robust_n: tuple[int, int, int] = (5, 5, 3),
        explore_n: int = 0,
        audit_on: bool = True,
        recheck_model: str | None = RECHECK_MODEL,
        log=print,
        lint_on: bool = True,
        followup_rounds: int = 2,
        followup_signals: int = 3,
        audit_reserve: float = 0.2,
        focus_on: bool = True,
        intent_on: bool = True,
        link_n: int = 4,
        rule_n: int = 4,
        voice_on: bool = True,
        whole_on: bool = True,
        standard_path: str | Path | None = None,
        strong_author: bool = True,
        on_result=None,
        should_stop=None,
    ) -> dict:
        """최종 구조 한 사이클 (agentic.cycle 순서): 위키 → 위키 점검 → 설계서 → 주제별 출제 → 본 시험 → 강건성
        → 약한 부분 추가 질문(최대 followup_rounds바퀴) → 탐색 → 감사 → 지표 · 리포트.
        단계마다 남은 돈(max_usd - 쓴 돈)을 상한으로 줌. 추가 질문은 감사 몫(audit_reserve)을 남기고 씀. 결과 파일은 out_dir에.
        on_result: 질문이 끝날 때마다 부르는 함수 (agentic.results, 서버가 실시간으로 저장).
        should_stop: 질문 · LLM을 부르기 전마다 물어보는 함수. True면 모든 단계를 멈추고 CycleStopped.
        중간에 실패해도 에러의 cost_usd에 그때까지 쓴 돈이 있음."""
        from agentic import (
            appendix,
            audit,
            author_whole,
            cycle,
            design,
            followup,
            metrics,
            report_html,
            robust,
            rules,
            standard,
            tables,
            wiki_lint,
        )
        from agentic import results as live
        from agentic import wiki as wiki_mod
        from agentic.author3 import author_doc

        out = Path(out_dir)
        out.mkdir(parents=True, exist_ok=True)

        def dump(name, obj):
            (out / name).write_text(
                json.dumps(obj, ensure_ascii=False, indent=1), encoding="utf-8"
            )

        cost: dict[str, float] = {}
        ledger = self.ledger = Ledger(should_stop)
        progress = live.Progress(
            on_result,
            not (any(robust_n) or followup_rounds or explore_n),
            ledger.usd,
        )

        def left():
            return max(0.0, max_usd - sum(cost.values()))

        # 단계마다 계획 · 채점 수와 멈춘 이유 (12/29 영동 #364 리뷰 2 · 3: 중간에 끝난 시험이 100%로 보이지 않게,
        # 뒤 단계가 실패해도 리포트는 나오게)
        stages: list[dict] = []

        def finished(stage: str, st: dict, planned: int | None):
            why = st.get("error") or ""
            if not why and st.get("status") in ("failed", "stopped"):
                why = "중간에 멈춤"
            done = [i for i in st["items"] if not i.get("error")]
            failed = [i for i in st["items"] if metrics.bot_failed(i)]
            if failed and len(failed) == len(st["items"]):
                why = why or "봇이 한 번도 답하지 못함 (주소 · 키 확인)"
                failed = []
            graded = len(done) + len(failed)  # 봇 오류는 오답으로 센 문항
            stages.append(
                {"stage": stage, "planned": planned, "graded": graded, "why": why}
            )

        @contextmanager
        def optional(stage: str):
            try:
                yield
            except Exception as e:  # noqa: BLE001  시험은 끝났으니 이 단계만 못 한 것으로 적고 리포트까지 감
                why = f"{type(e).__name__}: {e}"[:200]
                stages.append(
                    {"stage": stage, "planned": None, "graded": None, "why": why}
                )
                log(f"{stage}: 못 함 → 다음 단계로 ({why})")

        @contextmanager
        def spend(key: str, limit: float):
            """이 단계에서 쓴 돈을 cost에 남김 (중간에 실패해도)."""
            m = ledger.meter(limit)
            try:
                yield m
            finally:
                cost[key] = m.snapshot()["usd"]

        lib = self.load_docs(docs)
        if vlm := self.unpaid.pop(docs, 0.0):
            cost["docs.vlm"] = vlm
            ledger.meter(vlm).add_usd("docs.vlm", vlm)
        base = self.run_chat()
        pages = lib.pages
        by_doc: dict[str, list[dict]] = {}
        for p in pages:
            by_doc.setdefault(p["doc_id"], []).append(p)
        strong = (
            self.model_chat(recheck_model, RECHECK_EFFORT) if recheck_model else base
        )
        # 질문을 쓰는 모델: 함정 · 주제별 출제 · 말투 바꾸기 · 추가 질문 모두 (12/30). 끄면 기본 모델
        writer = strong if strong_author else base

        # ① 위키 (약관 끝의 인용 법령 부록은 안 읽힘. 검색 색인에는 그대로)
        wiki_pages, skipped = appendix.split(pages)
        for doc, nums in skipped.items():
            log(
                f"① 위키에서 뺀 법령 부록: {doc} {nums[0]}~{nums[-1]}쪽 중 {len(nums)}쪽"
            )
        if wiki_path and Path(wiki_path).exists():
            wiki = wiki_mod.load_wiki(wiki_path)
            log(f"① 위키 불러옴: 주제 {len(wiki['topics'])}개")
        else:
            m = ledger.meter(left())
            wiki = wiki_mod.build(
                wiki_pages,
                Metered(base, m, "wiki.extract"),
                Metered(base, m, "wiki.merge"),
                cache_dir=out / "wiki-cache",
            )
            wiki_mod.save(wiki, out / "wiki.json")
            cost["wiki"] = m.snapshot()["usd"]
            log(f"① 위키 만듦: 주제 {len(wiki['topics'])}개 ${cost['wiki']:.3f}")

        if (
            "links" not in wiki or "tables" not in wiki
        ):  # 표 · 관계 전에 만든 위키 (LLM 0번)
            wiki_mod.add_structure(wiki, wiki_pages)

        # ①b 위키 점검 (이미 점검한 위키면 건너뜀)
        if lint_on and not wiki.get("linted"):
            m = ledger.meter(left())
            got = wiki_lint.run(
                wiki,
                wiki_pages,
                Metered(base, m, "lint.check"),
                Metered(base, m, "lint.extract"),
                Metered(base, m, "lint.merge"),
                cache_dir=out / "lint-cache",
            )
            wiki = got["wiki"]
            wiki_mod.save(wiki, out / "wiki-linted.json")
            dump("lint-report.json", got["report"])
            cost["lint"] = m.snapshot()["usd"]
            log(
                f"①b 위키 점검: 표시 {wiki['linted']['flagged']}개 · 다시 뽑은 쪽 {wiki['linted']['reextractedPages']} · 충돌 {len(wiki['linted']['conflicts'])} ${cost['lint']:.3f}"
            )

        # ② 설계서
        plan = design.plan(wiki, mix)
        dump("design.json", plan)
        log(f"② 설계서: {len(plan['rows'])}칸, 주제 {plan['coverage']['topicsUsed']}개")

        # ③ 출제 (주제마다)
        m = ledger.meter(left())
        chats = {k: Metered(writer, m, k) for k in ("find", "write", "fix")}
        chats["recheck"] = Metered(strong, m, "recheck")
        chats["intent"] = Metered(strong, m, "intent")

        def author_one(doc, ps, types, focus):
            return author_doc(
                doc, ps, types, chats, all_pages=pages, focus=focus, intents=intent_on
            )

        bundles: list[dict] = []
        if rule_n:  # 규칙 셋이 함께 걸리는 사례 (0이면 안 함)
            relate = Metered(strong, m, "wiki.relate")
            try:
                wc = out / "wiki-cache"
                claims = rules.scope(
                    rules.place(rules.claims(wiki), pages),
                    pages,
                    Metered(strong, m, "rules.scope"),
                    wc,
                )
                bundles = rules.build(wiki, relate, cache_dir=wc, rows=claims)
                rules.fill(bundles, claims, Metered(strong, m, "rules.fill"), wc)
                rules.verify(
                    bundles,
                    pages,
                    Metered(strong, m, "rules.check"),
                    cache_dir=wc,
                )
                dump("rules.json", bundles)
                mods = [x for b in bundles for x in b["modifiers"]]
                log(
                    f"③ 규칙 연결: 묶음 {len(bundles)}개, 관계 {len(mods)}개 중 확인된 것 "
                    f"{sum(map(rules.usable, mods))}개"
                )
            except Exception as e:  # noqa: BLE001  관계를 못 만들어도 나머지 시험은 계속
                log(f"③ 규칙 연결 실패: {type(e).__name__} → 겹치는 사례 없이 계속")
                bundles = []
        # 문서가 한 번에 들어가면 강한 모델이 전체를 보고 출제, 아니면 위키 주제마다 (12/30)
        results: list[dict] = []
        whole = whole_on and author_whole.fits(wiki_pages)
        if whole:
            shown: dict[str, list[dict]] = {}
            for p in wiki_pages:
                shown.setdefault(p["doc_id"], []).append(p)
            exam = {k: Metered(strong, m, f"open.{k}") for k in ("open", "recheck")}
            differs: list[dict] = []
            if standard_path:  # 표준약관과 다르게 정한 곳 (코드만, 출제 힌트로만)
                differs = standard.compare(standard.load(standard_path), wiki_pages)
                dump("standard-diff.json", differs)
                log(f"③ 표준과 다른 곳: {len(differs)}개")
            try:
                results = cycle.author_whole(
                    shown,
                    sum(
                        n
                        for t, n in (mix or design.MIX).items()
                        if t != author_whole.TRAP
                    ),
                    {**exam, "intent": chats["intent"]},
                    bundles,
                    standard.hints(differs),
                )
                log(
                    f"③ 전체를 보고 출제: {sum(r['ok'] for r in results)}개 통과 / {len(results)}개"
                )
            except BudgetExceeded:
                raise
            except Exception as e:  # noqa: BLE001  한 번에 못 만들면 주제별로
                log(f"③ 전체 출제 실패: {type(e).__name__} → 주제별 출제로")
        whole = any(r.get("ok") for r in results)
        if whole:
            plan["coverage"] = cycle.page_coverage(results, wiki_pages)
        # 전체 출제가 됐으면 주제별 출제는 함정(문서에 없음)만
        rows = [r for r in plan["rows"] if not whole or r["type"] == author_whole.TRAP]
        if rows:
            results += cycle.author_topics(
                rows,
                by_doc,
                author_one,
                on_error=lambda e: not isinstance(e, BudgetExceeded),
                wiki=wiki if focus_on else None,
            )
            if link_n and not whole:  # 문서 간 관계에서 다중홉 문항
                results += cycle.author_links(
                    wiki.get("links", []),
                    by_doc,
                    author_one,
                    on_error=lambda e: not isinstance(e, BudgetExceeded),
                    limit=link_n,
                )
        if bundles:
            # 규칙 셋을 엮는 질문은 어려워 강한 모델이 씀 (12/30: 기본 모델 6개 중 1개, 강한 모델 8개 중 6개 통과)
            hard = {
                k: Metered(strong, m, f"rules.{k}")
                for k in ("find", "write", "fix", "recheck", "intent")
            }

            def author_combos(picks):
                return cycle.author_rules(
                    picks,
                    by_doc,
                    lambda doc, ps, types, focus: author_doc(
                        doc,
                        ps,
                        types,
                        hard,
                        all_pages=pages,
                        focus=focus,
                        intents=intent_on,
                    ),
                    lambda q, c: rules.needed(q, c, chats["intent"]),
                    on_error=lambda e: not isinstance(e, BudgetExceeded),
                )

            results += cycle.author_quota(results, bundles, author_combos, rule_n)
        (out / "author-results.jsonl").write_text(
            "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in results),
            encoding="utf-8",
        )
        suite, counters = cycle.to_suite(
            results, f"cycle-{out.name}", "최종 구조 한 사이클"
        )
        in_suite = {q["question"] for q in suite["questions"]}
        mixq = cycle.quota(
            [r for r in results if (r.get("q") or {}).get("question") in in_suite],
            bundles,
        )
        if voice_on:
            off: list[dict] = []
            try:
                mixq["voice"] = cycle.customer_voice(
                    suite,
                    Metered(writer, m, "voice"),
                    Metered(strong, m, "voice-check"),
                    off,
                )
            except Exception as e:  # noqa: BLE001  말투를 못 바꿔도 시험은 원래 질문으로 계속
                log(f"③ 고객 말투로 바꾸기 실패: {type(e).__name__} → 원래 질문으로")
            if off:
                dump("voice-dropped.json", off)
        cost["author"] = m.snapshot()["usd"]
        dump("suite.json", suite)
        dump("counters.json", counters)
        dump("quota.json", mixq)
        kinds = " · ".join(
            f"{k} {v['got']}/{v['want']}" for k, v in mixq["kinds"].items()
        )
        log(
            f"③ 구성: {kinds}, 함께 봐야 하는 문항 {mixq['joint']}/{mixq['total']}, "
            f"고객 말투 {mixq.get('voice', 0)}개"
        )
        log(
            f"③ 출제: {sum(1 for r in results if r.get('q'))}개 만듦 → 사용 {len(suite['questions'])}개 ${cost['author']:.3f}"
        )
        if not suite["questions"]:
            raise RuntimeError(
                "시험지에 쓸 문항이 없어요 (author-results.jsonl을 보세요)"
            )

        def regress(s: dict, name: str, reserve: float = 0.0) -> dict:
            ledger.check()
            limit = max(0.0, left() - reserve)
            rid = self.start(
                "regression",
                bot,
                docs,
                suite=s,
                budget=Budget(len(s["questions"]), 0, limit),
                background=False,
                on_result=progress.stage(name),
                meter=ledger.meter(limit),
            )
            st = self.store.load(rid)
            cost[name] = (st.get("usage") or {}).get("usd", 0.0)
            ledger.check()  # 이 단계에서 멈췄으면 다음 단계로 안 넘어감
            return st

        # ⑤ 본 시험
        main = regress(suite, "regression")
        finished("본 시험", main, len(suite["questions"]))
        log(
            f"⑤ 본 시험 {main['run_id']}: 틀림 {sum(1 for i in main['items'] if (i.get('verdict') or {}).get('verdict') not in cycle.GOOD)}개 ${cost['regression']:.3f}"
        )

        # ⑥ 강건성
        rob_items: list[dict] = []
        rq: list[dict] = []
        rob_run = exp_run = ""
        if any(robust_n):
            with optional("강건성"):
                unclear: list[dict] = []
                with spend("robust.make", left()) as m:
                    rq = robust.build(
                        cycle.passed(main["items"], suite["questions"]),
                        counters,
                        Metered(base, m, "paraphrase"),
                        *robust_n,
                        chat_check=Metered(strong, m, "paraphrase-check"),
                        dropped=unclear,
                    )
                if unclear:
                    dump("paraphrase-dropped.json", unclear)
                    log(
                        f"⑥ 바꿔 말하기 · 이어 묻기 {len(unclear)}개 버림: {unclear[0]['why']}"
                    )
                if rq:
                    rs = {
                        "suite_id": suite["suite_id"] + "-robust",
                        "personas": [],
                        "questions": rq,
                    }
                    rs["hash"] = cycle.suite_hash(rq)
                    dump("robust-suite.json", rs)
                    st = regress(rs, "robust")
                    rob_items, rob_run = st["items"], st["run_id"]
                    finished("강건성", st, len(rq))
                    log(f"⑥ 강건성 {st['run_id']}: {len(rq)}문항 ${cost['robust']:.3f}")

        # ⑦ 약한 부분 추가 질문 (오류 코드 → 전략, 본 점수와 따로)
        fu_items: list[dict] = []
        fu_logs: list[list[dict]] = []
        fu_runs: list[str] = []
        pool = main["items"] + rob_items
        asked = [it["question"] for it in pool]
        with optional("추가 질문"):
            for r in range(1, followup_rounds + 1):
                sigs = followup.signals(pool, None, followup_signals)
                if not sigs or left() <= audit_reserve:
                    log(
                        f"⑦ 추가 질문 {r}바퀴: {'신호 없음' if not sigs else '예산 부족'} → 멈춤"
                    )
                    break
                with spend(f"followup{r}.make", max(0.0, left() - audit_reserve)) as m:
                    fchats = {
                        k: Metered(writer, m, k) for k in ("find", "write", "fix")
                    }
                    fchats["recheck"] = Metered(strong, m, "recheck")
                    qs, flog = followup.make(
                        sigs,
                        by_doc,
                        lambda doc, ps, types, focus: author_doc(
                            doc, ps, types, fchats, all_pages=pages, focus=focus
                        ),
                        asked,
                        r,
                        on_error=lambda e: not isinstance(e, BudgetExceeded),
                        focused=focus_on,
                    )
                fu_logs.append(flog)
                dump(
                    f"followup{r}.json", {"signals": sigs, "log": flog, "questions": qs}
                )
                off = sum(len(x.get("offtopic") or []) for x in flog)
                if off:
                    log(f"⑦ 추가 질문 {r}바퀴: 약점과 다른 내용이라 버린 질문 {off}개")
                failed = next((x["error"] for x in flog if x.get("error")), "")
                if failed:  # 신호 하나의 출제가 실패 (나머지는 계속)
                    stages.append(
                        {
                            "stage": "추가 질문",
                            "planned": None,
                            "graded": None,
                            "why": failed,
                        }
                    )
                if not qs:
                    log(f"⑦ 추가 질문 {r}바퀴: 신호 {len(sigs)}개, 쓸 문항 없음 → 멈춤")
                    break
                fs = {
                    "suite_id": f"{suite['suite_id']}-followup{r}",
                    "personas": [],
                    "questions": qs,
                }
                fs["hash"] = cycle.suite_hash(qs)
                st = regress(fs, f"followup{r}", audit_reserve)
                fu_items += st["items"]
                finished(f"추가 질문 {r}바퀴", st, len(qs))
                fu_runs.append(st["run_id"])
                asked += [q["question"] for q in qs]
                wrong_n = sum(
                    1
                    for i in st["items"]
                    if (i.get("verdict") or {}).get("verdict") not in cycle.GOOD
                )
                log(
                    f"⑦ 추가 질문 {r}바퀴 {st['run_id']}: 신호 {len(sigs)} → {len(qs)}문항, 틀림 {wrong_n} ${cost[f'followup{r}.make'] + cost[f'followup{r}']:.3f}"
                )
                pool = st["items"]  # 다음 바퀴는 이번 추가 질문에서 틀린 것만 신호로

        # ⑦b 탐색 (본 점수와 따로, 기본 꺼짐)
        exp_items: list[dict] = []
        if explore_n:
            with optional("탐색"):
                seeds = cycle.seeds_from_wrong(main["items"], 3)
                rid = self.start(
                    "explore",
                    bot,
                    docs,
                    seeds=seeds,
                    budget=Budget(
                        cycle.explore_total(explore_n, seeds), explore_n * 2, left()
                    ),
                    background=False,
                    on_result=progress.stage("explore"),
                    meter=ledger.meter(left()),
                )
                ledger.check()
                st = self.store.load(rid)
                cost["explore"] = (st.get("usage") or {}).get("usd", 0.0)
                exp_items, exp_run = st["items"], rid
                finished("탐색", st, None)  # 스스로 끝낼 수 있어 계획 수는 없음
                log(
                    f"⑦ 탐색 {rid}: {len(exp_items)}문항, 에이전트가 고른 행동 {len(st.get('steps') or [])}번 ${cost['explore']:.3f}"
                )

        # ⑧ 감사
        au = {"invalid": {}, "checked": [], "okSample": {"checked": 0, "invalid": 0}}
        if audit_on:
            with optional("감사"):
                with spend("audit", left()) as m:
                    au = audit.run(
                        main["items"] + rob_items + fu_items,
                        pages,
                        Metered(strong, m, "audit"),
                    )
                # 답이 비면 에러 없이 지나가서 따로 적음
                if miss := len(au["unanswered"]):
                    n = len(au["checked"])
                    stages.append(
                        {
                            "stage": "감사",
                            "planned": n + miss,
                            "graded": n or None,  # 하나도 못 했으면 '못 함'
                            "why": f"{miss}문항은 다시 푼 답이 비어 있음",
                        }
                    )
            dump("audit.json", au)
            progress.excluded(au["invalid"])
            log(
                f"⑧ 감사: {len(au['checked'])}문항 다시 풀기 → 무효 {len(au['invalid'])}개 ${cost['audit']:.3f}"
            )

        # ⑨ 지표 · 리포트
        items = main["items"] + rob_items + fu_items + exp_items
        met = metrics.compute(items, au["invalid"], plan["coverage"])
        met["followup"] = followup.summary(items, fu_logs, au["invalid"])
        if wiki.get("linted"):
            met["wikiLint"] = wiki["linted"]
        met["quota"] = mixq
        met["rules"] = cycle.rule_results(results, items)
        met["docIssues"] = tables.audit(tables.grids(pages))
        met["audit"] = {
            "checked": len(au["checked"]),
            "okSample": au["okSample"],
            "unanswered": au.get("unanswered", []),
        }
        met["progress"] = stages
        met["cost"] = {k: round(v, 4) for k, v in cost.items()} | {
            "total": round(sum(cost.values()), 4)
        }
        met["runs"] = {
            "regression": main["run_id"],
            "robust": rob_run,
            "explore": exp_run,
            "followup": fu_runs,
        }
        dump("metrics.json", met)
        meta = {
            "봇": bot.get("name", ""),
            "문서": ", ".join(sorted(by_doc)),
            "문항": f"본 {len(main['items'])} · 강건성 {len(rob_items)} · 추가 {len(fu_items)} · 탐색 {len(exp_items)}",
            "비용": f"${met['cost']['total']:.2f}",
        }
        (out / "report.html").write_text(
            report_html.render(met, items, meta, au["invalid"]), encoding="utf-8"
        )
        log(f"⑨ 리포트: {out / 'report.html'} (총 ${met['cost']['total']:.3f})")
        return {"metrics": met, "suite": suite, "out": str(out)}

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

    def paths(self, run_id: str) -> dict:
        """실행 결과 파일 경로 (호스트가 코드로 읽을 때)."""
        d = self.store.root / run_id
        return {
            n: str(d / f)
            for n, f in (
                ("state", "state.json"),
                ("events", "events.jsonl"),
                ("report", "report.json"),
                ("suite", "suite.json"),
            )
        }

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
