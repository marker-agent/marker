"""Explore · Regression 실행.

Explore (자율 탐색)
  1. 시드 질문(없으면 문서에서 basic 질문을 만듦)을 봇에게 묻고 고정 Harness로 채점
  2. Planner가 상태를 보고 다음 행동을 고름
       probe_boundary / probe_exception  약점 근처 근거로 탐색 질문을 만들어 묻고 채점
       follow_reference                 근거가 가리키는 조항을 찾아 근거로 더함 (Recursive)
       search_evidence                  검색어를 바꿔 근거를 더 찾음 (Query Rewriting · Iterative)
       finish                           끝
  3. 예산(질문 수 · 판단 횟수 · 돈) 안에서 반복. 틀린 답은 원인별로 약점(Finding)으로 묶음
  4. 끝나면 약점을 회귀 시험지(suite.json)로 내보냄

Regression (고정 시험)
  시험지 질문을 그대로 묻고 같은 Harness로 채점. Planner를 부르지 않음 → 버전끼리 비교 가능

봇과의 대화는 connect.clarify.converse (#173): 봇이 되물으면 모범 답의 갈래 중 하나로 조건을 줌.
"""

from __future__ import annotations

import time
from dataclasses import asdict

from connect.clarify import converse
from evidence.index import chunk_id

from marker_agent.harness import Harness, page_block
from marker_agent.llm import BudgetExceeded, Meter
from marker_agent.planner import Planner
from marker_agent.probes import make_probes
from marker_agent.rag import Library
from marker_agent.state import BAD, Budget, Finding, Item, RunState, Store, suite_hash

KIND_OF = {"probe_boundary": "boundary", "probe_exception": "exception"}


class Runner:
    def __init__(
        self,
        bot: dict,
        library: Library,
        harness: Harness,
        planner: Planner | None,
        probe_chat,
        classify,
        store: Store,
        meter: Meter,
        sleep=time.sleep,
    ):
        self.bot, self.lib, self.h, self.planner = bot, library, harness, planner
        self.probe_chat, self.classify = probe_chat, classify
        self.store, self.meter, self.sleep = store, meter, sleep
        self.stop_requested = False

    # ── 공통: 하나 묻고 채점 ──
    def ask_and_grade(self, st: RunState, item: Item) -> Item:
        q = {
            "id": item.qid,
            "text": item.question,
            "clarifyWith": item.clarify_with or None,
        }
        try:
            got = converse(
                self.bot,
                q,
                classify=self.classify,
                sleep=self.sleep,
                condition_for=self.h.condition_for,
            )
            item.answer, item.turns = got.get("answer"), got.get("turns", [])
            clarified = got.get("clarifiedWith")
            if got.get("clarifyExhausted"):
                item.verdict = {
                    "verdict": "missed",
                    "cause": "되묻기만 계속함",
                    "a": {},
                    "b": {},
                    "clash": [],
                }
            else:
                item.verdict = self.h.grade(item.question, item.answer, clarified)
        except BudgetExceeded:
            raise
        except Exception as e:  # 봇 오류 · 채점 실패는 그 질문만 실패로 적고 계속
            item.error = f"{type(e).__name__}: {e}"[:300]
        st.items.append(item)
        self.store.event(
            st.run_id,
            "graded",
            qid=item.qid,
            origin=item.origin,
            verdict=item.verdict.get("verdict"),
            cause=item.verdict.get("cause"),
            error=item.error,
        )
        self.update_findings(st, item)
        st.usage = self.meter.snapshot()
        self.store.save(st)
        return item

    def update_findings(self, st: RunState, item: Item):
        if item.verdict.get("verdict") not in BAD:
            return
        cause = item.verdict.get("cause") or "틀림"
        cid = item.chunk_id or next(iter(item.verdict.get("pages", [])), "")
        for f in st.findings:  # 같은 원인 + 같은 근거 쪽이면 같은 약점
            if f.kind == cause and (cid in f.chunk_ids or not cid):
                f.items.append(item.qid)
                return
        st.findings.append(
            Finding(
                f"F{len(st.findings) + 1}",
                cause,
                f"{cause}: {item.question}",
                [item.qid],
                [cid] if cid else [],
            )
        )

    def _qid(self, st: RunState, prefix: str) -> str:
        return f"{prefix}{len(st.items) + 1:03d}"

    def budget_left(self, st: RunState) -> int:
        return st.budget.max_questions - len(st.items)

    # ── 상태 요약 (Planner 입력) ──
    def state_text(self, st: RunState) -> str:
        L = [
            f"남은 예산: 질문 {self.budget_left(st)}개 · 판단 {st.budget.max_steps - len(st.steps)}번 · ${max(st.budget.max_usd - self.meter.usd, 0):.2f}"
        ]
        L.append("물은 질문과 채점:")
        for i in st.items[-25:]:
            v = i.verdict.get("verdict", "오류" if i.error else "?")
            L.append(
                f"- {i.qid} [{i.origin}] {i.question[:80]} → {v}{' · ' + i.verdict.get('cause', '') if v in BAD else ''} (근거 {','.join(i.verdict.get('pages', [])[:3])})"
            )
        L.append("찾은 약점:" if st.findings else "찾은 약점: 아직 없음")
        for f in st.findings:
            L.append(
                f"- {f.fid} {f.kind} · 질문 {len(f.items)}개 · 근거 {','.join(f.chunk_ids)}"
            )
        if st.evidence:
            L.append("더 모은 근거: " + ", ".join(list(st.evidence)[-10:]))
        L.append("지금까지 행동: " + " → ".join(s["action"] for s in st.steps[-10:]))
        return "\n".join(L)

    def _pages_for_target(self, st: RunState, target: str) -> list[dict]:
        """target(쪽 id · 약점 id · 질문 id) → 근거 쪽 목록."""
        ids = []
        f = next((f for f in st.findings if f.fid == target), None)
        if f:
            ids = f.chunk_ids
            for qid in f.items:
                it = next((i for i in st.items if i.qid == qid), None)
                if it:
                    ids += it.verdict.get("pages", [])[:2]
        else:
            it = next((i for i in st.items if i.qid == target), None)
            ids = it.verdict.get("pages", [])[:3] if it else [target]
        pages = []
        for cid in dict.fromkeys(ids):
            p = self.lib.get(cid) or (
                {"chunk_id": cid, "text": st.evidence[cid]}
                if cid in st.evidence
                else None
            )
            if p:
                pages.append(p)
        if not pages and st.wrong():  # 대상이 없으면 가장 최근 틀린 답의 근거
            return self._pages_for_target(st, st.wrong()[-1].qid)
        return pages[:4]

    # ── Explore ──
    def explore(self, st: RunState, seeds: list[dict]) -> RunState:
        st.status, st.started = "running", time.time()
        self.store.save(st)
        try:
            if not seeds:
                seeds = self.seed_from_docs(st)
            for s in seeds:
                if self.budget_left(st) <= 0 or self.stop_requested:
                    break
                self.ask_and_grade(
                    st,
                    Item(
                        s.get("id") or self._qid(st, "S"),
                        s.get("text") or s["question"],
                        "seed",
                        clarify_with=s.get("clarifyWith") or "",
                    ),
                )
            while (
                self.budget_left(st) > 0
                and len(st.steps) < st.budget.max_steps
                and not self.stop_requested
            ):
                step = self.planner.next(self.state_text(st))
                step["at"] = len(st.items)
                st.steps.append(step)
                self.store.event(st.run_id, "decide", **step)
                if step["action"] == "finish":
                    break
                self.act(st, step)
                self.store.save(st)
            st.status = "stopped" if self.stop_requested else "done"
        except BudgetExceeded as e:
            st.status, st.error = "done", f"예산 소진: {e}"
        except Exception as e:
            st.status, st.error = "failed", f"{type(e).__name__}: {e}"[:500]
        st.ended, st.usage = time.time(), self.meter.snapshot()
        self.store.save(st)
        self.export_suite(st)
        return st

    def act(self, st: RunState, step: dict):
        a = step["action"]
        if a in KIND_OF:
            pages = self._pages_for_target(st, step.get("target", ""))
            if not pages:
                step["result"] = "근거 없음"
                return
            probes, dropped = make_probes(
                self.probe_chat,
                pages,
                step.get("focus", ""),
                KIND_OF[a],
                st.asked(),
                n=min(3, self.budget_left(st)),
            )
            step["result"] = f"질문 {len(probes)}개 (버림 {len(dropped)})"
            self.store.event(st.run_id, "probes", made=probes, dropped=dropped)
            parent = step.get("target", "")
            for p in probes:
                if self.budget_left(st) <= 0:
                    break
                self.ask_and_grade(
                    st,
                    Item(
                        self._qid(st, "P"),
                        p["question"],
                        p["kind"],
                        parent=parent,
                        intended=p["intended_answer"],
                        intended_quote=p["quote"],
                        chunk_id=p["chunkId"],
                    ),
                )
        elif a == "follow_reference":
            got = []
            for p in self._pages_for_target(st, step.get("target", "")):
                for r in self.lib.follow_references(p):
                    st.evidence.setdefault(r["chunk_id"], r["text"])
                    got.append(f"{r['ref']}→{r['chunk_id']}")
            step["result"] = ", ".join(got) or "참조 없음"
        elif a == "search_evidence":
            hits = self.lib.iterative(step.get("focus") or step.get("target", ""), k=3)
            for h in hits:
                st.evidence.setdefault(h["chunk_id"], h["text"])
            step["result"] = ", ".join(h["chunk_id"] for h in hits) or "없음"

    def seed_from_docs(self, st: RunState, n: int = 3) -> list[dict]:
        """시드 질문이 없으면 문서 곳곳의 쪽으로 basic 질문을 만든다 (문서마다 고르게)."""
        by_doc: dict[str, list] = {}
        for p in self.lib.pages:
            by_doc.setdefault(p["doc_id"], []).append(p)
        picks = []
        for ps in by_doc.values():
            ps = [p for p in ps if len(p["text"]) > 300]
            if ps:
                picks.append(ps[len(ps) // 2])
        pages = [self.lib.get(chunk_id(p)) for p in picks[:n]]
        probes, _ = make_probes(
            self.probe_chat,
            pages,
            "문서의 핵심 규정을 묻는 보통 질문",
            "basic",
            [],
            n=n,
        )
        self.store.event(st.run_id, "seeds", made=probes)
        return [
            {"id": f"S{i + 1:03d}", "text": p["question"]} for i, p in enumerate(probes)
        ]

    def export_suite(self, st: RunState) -> dict:
        """틀린 답과 그 탐색 질문들 → 회귀 시험지. Regression 모드 입력."""
        wrong = {i.qid for i in st.wrong()}
        keep = [
            i
            for i in st.items
            if i.qid in wrong
            or i.parent in wrong
            or any(i.qid in f.items for f in st.findings)
        ]
        qs = [
            {
                "qid": i.qid,
                "question": i.question,
                "clarify_with": i.clarify_with,
                "origin": i.origin,
                "intended": i.intended,
                "finding": next((f.fid for f in st.findings if i.qid in f.items), ""),
            }
            for i in keep
        ]
        suite = {
            "suite_id": f"suite-{st.run_id}",
            "from_run": st.run_id,
            "questions": qs,
            "hash": suite_hash(qs),
        }
        self.store.write(st.run_id, "suite.json", suite)
        return suite

    # ── Regression ──
    def regression(self, st: RunState, suite: dict) -> RunState:
        st.status, st.started = "running", time.time()
        st.suite_id, st.suite_hash = (
            suite["suite_id"],
            suite.get("hash") or suite_hash(suite["questions"]),
        )
        st.budget = Budget(
            max_questions=len(suite["questions"]),
            max_steps=0,
            max_usd=st.budget.max_usd,
        )
        self.store.save(st)
        try:
            for q in suite["questions"]:
                if self.stop_requested:
                    break
                self.ask_and_grade(
                    st,
                    Item(
                        q["qid"],
                        q["question"],
                        "suite",
                        intended=q.get("intended", ""),
                        clarify_with=q.get("clarify_with", ""),
                    ),
                )
            st.status = "stopped" if self.stop_requested else "done"
        except BudgetExceeded as e:
            st.status, st.error = "done", f"예산 소진: {e}"
        except Exception as e:
            st.status, st.error = "failed", f"{type(e).__name__}: {e}"[:500]
        st.ended, st.usage = time.time(), self.meter.snapshot()
        self.store.save(st)
        return st


def item_dict(i: Item) -> dict:
    return asdict(i)


__all__ = ["Runner", "page_block", "item_dict"]
