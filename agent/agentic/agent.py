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

import re
import time
import uuid
from dataclasses import asdict, fields
from http.client import HTTPException
from typing import TypedDict

from connect.clarify import converse
from connect.http_bot import BotError
from connect.http_bot import ask as bot_ask
from evidence.index import chunk_id
from evidence.table_rows import parse_tables
from langgraph.graph import END, START, StateGraph
from langsmith import tracing_context
from prompts.fence import fence

from agentic import dialogue, intent, jevgrade, metrics, tables
from agentic.harness import Harness, page_block
from agentic.llm import BudgetExceeded, Meter, Stopped
from agentic.personas import normalize, pick
from agentic.planner import Planner
from agentic.probes import make_probes, paraphrase
from agentic.rag import Library
from agentic.results import to_result
from agentic.review import solid
from agentic.state import BAD, Budget, Finding, Item, RunState, Store, suite_hash
from agentic.vet import duplicate_of, similarity, standalone_issue, vet

RECHECK_MAX_SIM = 0.8  # 말투 바꿔 다시 묻기: 원래 질문과 이보다 비슷하면 안 물음 (12/22 E2 P008 "있어요→있나요")

KIND_OF = {
    "probe_boundary": "boundary",
    "probe_exception": "exception",
    "probe_similar": "similar",
    "probe_table_row": "table_row",
}


class Flow(TypedDict):
    """그래프 안의 작업 대기열. 봇 설정과 실행 기록은 기존 RunState에만 둔다."""

    pending: list[Item]
    cursor: int
    step: dict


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
        self.probe_level = (
            "L2"  # 탐색 질문 말투 (probes.LEVELS): 근거로 만든 뒤 사용자 말로 바꿈
        )
        self.stop_requested = False
        self.on_result = None  # 질문이 끝날 때마다 부를 함수 (agentic.results)
        self.jev = (
            None  # agentic.jevgrade.JevGrader (Runtime이 붙임). 없으면 LLM 채점만
        )

    # ── 공통: 하나 묻고 채점 ──
    def _share(self, st: RunState, item: Item):
        """출제 쪽을 모범 답 근거에 넣고(Harness.set_source), 다시 묻기(paraphrase)는 원래 질문의 모범 답을 같이 씀."""
        if item.chunk_id:
            self.h.set_source(item.question, item.chunk_id)
        if item.origin == "paraphrase" and item.parent:
            orig = next((i for i in st.items if i.qid == item.parent), None)
            if orig is not None:
                self.h.share_expected(item.question, orig.question)

    def _grade(self, st: RunState, item: Item, clarified: str | None) -> dict:
        """채점. 다시 묻기(paraphrase)에 봇이 원래 질문과 글자까지 같은 답을 했으면 원래 판정을 그대로 씀:
        같은 답 · 같은 모범 답인데 질문 끝말("있어요?" / "있나요?")만 달라 심판이 판정을 뒤집는 흔들림을 막음
        (12/22 E2 P007 ↔ P008, 둘 다 "▶ 60일 이상"인데 contradiction ↔ grounded)."""
        if item.origin == "paraphrase" and item.parent:
            orig = next((i for i in st.items if i.qid == item.parent), None)
            if (
                orig is not None
                and orig.verdict
                and _same_text(orig.answer, item.answer)
                and (orig.clarified or "") == (clarified or "")
            ):
                return {**orig.verdict, "sameAnswerAs": orig.qid}
        c = intent.card(item)
        gq = item.grade_question or item.question
        jv = None
        if self.jev is not None and c is not None:
            jv = self.jev.judge(gq, c, item.answer or "", clarified)
        skip = bool(jv and jv.get("confident")) and not self.jev.shadow
        sampled = skip and self.jev.take_sample()
        if skip and not sampled:
            return jevgrade.apply(jv, None)
        v = self._grade_llm(item, clarified, c)
        if jv is None:
            return {**v, "judge": "llm"}
        if self.jev.shadow:
            return jevgrade.record(jv, v)
        out = jevgrade.apply(jv, v)
        if sampled:
            out["jevSample"] = True
        return out

    def _grade_llm(self, item: Item, clarified: str | None, c: dict | None) -> dict:
        gq = item.grade_question or item.question
        v = self.h.grade(gq, item.answer, clarified)
        # ③ 채점 (agentic.intent): 출제 의도 카드가 있으면 의도한 답으로도 채점해 엮음
        if c is None:
            decision = intent.WRONG if v.get("verdict") in BAD else intent.OK
            return intent.trap({**v, "decision": decision}, item.skill)
        iv = intent.judge_intent(
            gq, item.answer or "", c, self.h.chat_intent, clarified
        )
        return intent.combine(v, c, iv)

    def _with_dialogue(self, item: Item, v: dict) -> dict:
        """되묻기 결과를 판정에 덧입힘 (agentic.dialogue, m4). 모범 답은 채점 때 만든 것(캐시)이라 LLM 안 부름."""
        exp = self.h.expected(item.question) if item.clarify_count else None
        return dialogue.apply(v, item.clarify_count, item.clarified or None, exp)

    def _with_tables(self, item: Item, v: dict) -> dict:
        """금액 · 비율이 표의 맞는 칸에서 왔는지 (agentic.tables, LLM 0번). 어긋나면 확인 필요. Jev가 맞다고 한 답도 봄."""
        q = f"{item.grade_question or item.question} {item.clarified or ''}"
        return tables.flag(
            v, q, item.answer or "", item.intended or "", self.lib.pages, intent.REVIEW
        )

    def ask_and_grade(self, st: RunState, item: Item) -> Item:
        self._share(
            st, item
        )  # 되묻기 조건(condition_for)도 같은 모범 답에서 고르게 묻기 전에
        q = {
            "id": item.qid,
            "text": item.question,
            "clarifyWith": item.clarify_with or None,
        }
        try:
            before, extra = [], {}
            if item.prelude:  # 멀티턴: 앞 턴을 같은 대화로 먼저 보내고 이어서 묻기
                sid = uuid.uuid4().hex
                for say in item.prelude:
                    r = bot_ask(self.bot, say, sleep=self.sleep, session_id=sid)
                    before += [
                        {"role": "marker", "text": say},
                        {"role": "bot", "text": r.get("answer", "")},
                    ]
                extra["new_session"] = lambda: sid
            got = converse(
                self.bot,
                q,
                classify=self.classify,
                sleep=self.sleep,
                condition_for=self.h.condition_for,
                **extra,
            )
            item.answer = got.get("answer")
            item.turns = before + got.get("turns", [])
            item.latency_ms = int(got.get("latency_ms") or 0)
            clarified = got.get("clarifiedWith")
            item.clarified = clarified or ""
            item.clarify_count = int(got.get("clarifyCount") or 0)
            if got.get("clarifyExhausted"):
                item.verdict = {
                    "verdict": "missed",
                    "cause": "되묻기만 계속함",
                    "a": {},
                    "b": {},
                    "clash": [],
                    "clarifyCount": item.clarify_count,
                }
            else:
                item.verdict = self._with_tables(
                    item,
                    self._with_dialogue(item, self._grade(st, item, clarified)),
                )
        except BudgetExceeded:
            raise
        except Exception as e:  # 봇 오류 · 채점 실패는 그 질문만 실패로 적고 계속
            item.error = f"{type(e).__name__}: {e}"[:300]
            # HTTPException: 봇 답이 중간에 잘림 (http_bot이 BotError로 안 바꿈)
            item.bot_failed = item.answer is None and isinstance(
                e, (BotError, HTTPException)
            )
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
        self._tell(st, item)
        return item

    def _stopping(self) -> bool:
        """이 실행만 멈춤(Runtime.stop) 또는 사이클 전체를 멈춤(should_stop)."""
        return self.stop_requested or self.meter.stopping()

    def _tell(self, st: RunState, item: Item):
        """끝난 질문을 서버에 알림. 받는 쪽이 실패해도 시험은 계속 (결과는 state.json에 있음)."""
        if self.on_result is None:
            return
        try:
            self.on_result(
                to_result(
                    item,
                    self.bot,
                    self.lib.get,
                    st.run_id,
                    len(st.items),
                    st.budget.max_questions,
                    st.mode == "regression",  # 탐색은 질문을 스스로 정해 최대 수만 앎
                    self.meter.snapshot()["usd"],
                )
            )
        except Exception as e:  # noqa: BLE001
            self.store.event(
                st.run_id, "on_result_failed", qid=item.qid, error=type(e).__name__
            )

    def update_findings(self, st: RunState, item: Item):
        """약점 묶기. 한 번 틀리면 후보(candidate), 같은 원인 · 같은 근거로 두 번 이상 틀리거나
        말투를 바꿔 다시 물어도 틀리면 확인됨(confirmed). 다시 물었는데 맞히면 반대 증거로 notes에 남김 (12/21).
        확인됨으로 올릴 때는 두 심판이 같은 종류로 틀렸다고 한 문항(review.solid)만 센다 (12/22 Astra 합의):
        한쪽만 틀렸다고 했거나 종류가 갈린 문항은 묶되 확인 근거로 안 씀 → 사람 확인 목록."""
        bad = item.verdict.get("verdict") in BAD
        if item.origin == "paraphrase":  # 다시 묻기: 원래 질문이 든 약점에 붙임
            f = next((f for f in st.findings if item.parent in f.items), None)
            if f is not None:
                cause = item.verdict.get("cause") or "틀림"
                if bad and item.verdict.get("sameAnswerAs"):
                    # 같은 답을 복사한 판정은 독립 확인이 아님 (12/22 Astra 검토): 상태는 그대로
                    f.items.append(item.qid)
                    f.notes.append(f"{item.qid}: 같은 답 반복 (독립 확인 아님)")
                elif bad and cause != f.kind:
                    f.items.append(item.qid)
                    f.notes.append(
                        f"{item.qid}: 말을 바꾸니 다른 원인으로 틀림 ({cause})"
                    )
                elif bad:
                    f.items.append(item.qid)
                    orig = next((i for i in st.items if i.qid == item.parent), None)
                    if solid(item.verdict) and orig is not None and solid(orig.verdict):
                        f.status = "confirmed"
                        f.notes.append(f"{item.qid}: 말을 바꿔도 틀림 ({item.level})")
                    else:
                        f.notes.append(
                            f"{item.qid}: 말을 바꿔도 틀림, 심판이 갈려 확인 보류 ({item.level})"
                        )
                else:
                    f.notes.append(f"{item.qid}: 말을 바꾸니 맞힘 ({item.level})")
                return
        if not bad:
            return
        cause = item.verdict.get("cause") or "틀림"
        # 근거 쪽: 출제 근거 → 채점(A)이 인용한 쪽 → 검색 1위 쪽 순 (검색 순서보다 인용이 진짜 근거, 12/21)
        cid = (
            item.chunk_id
            or (item.verdict.get("a") or {}).get("chunkId")
            or next(iter(item.verdict.get("pages", [])), "")
        )
        # 같은 원인 + 같은 근거 쪽이면 같은 약점. 조항과 상관없는 봇 버릇(되묻고 답 안 함 등)은 원인만으로 묶음
        anywhere = cause in dialogue.BEHAVIOR_CAUSES
        for f in st.findings:
            if f.kind == cause and (anywhere or cid in f.chunk_ids or not cid):
                f.items.append(item.qid)
                sure = [i for i in st.items if i.qid in f.items and solid(i.verdict)]
                if len(sure) >= 2:
                    f.status = "confirmed"
                elif f.status != "confirmed":
                    f.notes.append(
                        f"{item.qid}: 같은 원인 {len(f.items)}번째, 심판 일치는 {len(sure)}개라 확인 보류"
                    )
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

    def regrade(self, old: dict, st: RunState) -> RunState:
        """저장된 실행(old = state.json)의 봇 답을 지금 채점기로 다시 채점 (봇 · 출제는 다시 안 부름).
        채점기를 고친 뒤 같은 답으로 전후 비교할 때 씀 (차등 테스트). 약점도 새 판정으로 다시 묶음."""
        st.status, st.started = "running", time.time()
        st.steps, st.evidence = (
            list(old.get("steps", [])),
            dict(old.get("evidence", {})),
        )
        try:
            for d in old.get("items", []):
                item = _item_from(d)
                item.verdict, item.error = {}, d.get("error", "")
                item.bot_failed = metrics.bot_failed(d)  # 예전 실행엔 이 칸이 없음
                if not item.clarified:
                    item.clarified = _clarified_from_turns(item.turns)
                if not item.clarify_count:
                    item.clarify_count = dialogue.from_turns(item.turns)[0]
                self._share(st, item)
                if d.get("error") or item.answer is None:
                    item.verdict = d.get("verdict") or {}
                elif (d.get("verdict") or {}).get("cause") == "되묻기만 계속함":
                    item.verdict = d["verdict"]  # 대화에서 정해진 판정 (채점기 안 거침)
                else:
                    item.verdict = self._with_tables(
                        item,
                        self._with_dialogue(
                            item, self._grade(st, item, item.clarified or None)
                        ),
                    )
                st.items.append(item)
                self.update_findings(st, item)
                st.usage = self.meter.snapshot()
                self.store.save(st)
            st.status = "done"
        except BudgetExceeded as e:
            st.status, st.error = "done", f"예산 소진: {e}"
        st.ended = time.time()
        st.usage = self.meter.snapshot()
        self.store.save(st)
        return st

    def budget_left(self, st: RunState) -> int:
        return st.budget.max_questions - len(st.items)

    # ── 상태 요약 (Planner 입력) ──
    REPEAT_CHECK = {"follow_reference", "search_evidence", "probe_paraphrase"}

    def _done_before(self, st: RunState, step: dict) -> dict | None:
        """질문을 새로 만들지 않는 행동을 같은 대상으로 이미 했으면 그 단계 (결과가 같을 것이라 낭비)."""
        if step.get("action") not in self.REPEAT_CHECK:
            return None
        return next(
            (
                s
                for s in st.steps
                if s.get("action") == step["action"]
                and s.get("target", "") == step.get("target", "")
            ),
            None,
        )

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
                f"- {f.fid} [{'확인됨' if f.status == 'confirmed' else '후보'}] {f.kind} · 질문 {','.join(f.items)} · 근거 {','.join(f.chunk_ids)}"
                + (f" · {'; '.join(f.notes[-2:])}" if f.notes else "")
            )
        if st.evidence:
            L.append("더 모은 근거: " + ", ".join(list(st.evidence)[-10:]))
        probed: dict[str, set] = {}
        for i in st.items:
            if i.chunk_id:
                probed.setdefault(i.chunk_id, set()).add(i.intended[:20] or "?")
        if probed:
            L.append(
                "이미 찌른 근거 쪽 · 의도한 답 (같은 것을 또 묻지 말 것): "
                + " / ".join(f"{c}: {', '.join(sorted(v))}" for c, v in probed.items())
            )
        L.append(
            "지금까지 행동 (대상 → 결과, 같은 행동 · 같은 대상은 다시 고르지 말 것):"
        )
        for s in st.steps[-10:]:
            L.append(
                f"- {s['action']}({s.get('target', '')}) → {(s.get('result') or '')[:80]}"
            )
        return "\n".join(L)

    def _pages_for_target(self, st: RunState, target: str) -> list[dict]:
        """target(쪽 id · 약점 id · 질문 id) → 근거 쪽 목록."""
        ids = []
        f = next((f for f in st.findings if f.fid == target), None)
        if f:
            ids = list(f.chunk_ids)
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
        if not pages and (wrong := st.wrong()) and target != wrong[-1].qid:
            return self._pages_for_target(st, wrong[-1].qid)
        return pages[:4]

    def explore(self, st: RunState, seeds: list[dict]) -> RunState:
        self._run(st, seeds)
        self.export_suite(st)
        return st

    def regression(self, st: RunState, suite: dict) -> RunState:
        questions = suite["questions"]
        st.suite_id = suite["suite_id"]
        st.suite_hash = suite.get("hash") or suite_hash(questions)
        st.budget = Budget(len(questions), 0, st.budget.max_usd)
        return self._run(st, questions)

    def _run(self, st: RunState, questions: list[dict]) -> RunState:
        st.status, st.started = "running", time.time()
        self.store.save(st)
        try:
            # 질문 한 건당 한 노드, 판단 한 번당 최대 두 노드(계획 + 행동).
            limit = (
                max(0, st.budget.max_questions) + 2 * max(0, st.budget.max_steps) + 5
            )
            with tracing_context(enabled=False):
                self._graph(st, questions).invoke(
                    {"pending": [], "cursor": 0, "step": {}},
                    config={"recursion_limit": limit},
                )
            st.status = "stopped" if self._stopping() else "done"
        except BudgetExceeded as e:
            st.status, st.error = "done", f"예산 소진: {e}"
        except Exception as e:
            st.status, st.error = "failed", f"{type(e).__name__}: {e}"[:500]
        except Stopped:
            st.status = "stopped"
        st.ended, st.usage = time.time(), self.meter.snapshot()
        self.store.save(st)
        return st

    def _graph(self, st: RunState, questions: list[dict]):
        def prepare(flow: Flow):
            if self._stopping() or self.budget_left(st) <= 0:
                return {}
            # 백그라운드에서 색인을 먼저 준비한다. 모델 로딩 실패 시 봇을 호출하지 않는다.
            _ = self.lib.index
            if self._stopping():
                return {}
            if st.mode == "regression":
                pending = [
                    Item(
                        q["qid"],
                        q["question"],
                        q.get("origin")
                        if q.get("origin")
                        in (
                            "paraphrase",
                            "repeat",
                            "multiturn",
                            "multiturn_solo",
                            "followup",
                        )
                        else "suite",
                        parent=q.get("parent") or "",
                        prelude=list(q.get("prelude") or []),
                        grade_question=q.get("grade_question", ""),
                        topic=q.get("topic", ""),
                        intended=q.get("intended", ""),
                        intended_quote=q.get("intended_quote", ""),
                        chunk_id=q.get("chunk_id", ""),
                        chunk_ids=list(q.get("chunk_ids") or []),
                        clarify_with=q.get("clarify_with", ""),
                        level=q.get("level", ""),
                        persona=q.get("persona", ""),
                        skill=q.get("skill", ""),
                    )
                    for q in questions
                ]
            else:
                pending = [
                    Item(
                        q.get("id") or f"S{i:03d}",
                        q.get("text") or q["question"],
                        "seed",
                        clarify_with=q.get("clarifyWith") or "",
                        # 사람 시험지 시드는 정답지가 곧 출제 의도 (gold_answer)
                        intended=q.get("intended") or q.get("gold_answer") or "",
                        skill=q.get("skill", ""),
                        intended_quote=q.get("intended_quote", ""),
                        chunk_id=q.get("chunk_id", ""),
                        level=q.get("level", ""),
                        persona=q.get("persona", ""),
                    )
                    for i, q in enumerate(
                        (questions or self.seed_from_docs(st))[: self.budget_left(st)],
                        len(st.items) + 1,
                    )
                ]
            return {"pending": pending}

        def route(flow: Flow):
            if self._stopping() or self.budget_left(st) <= 0:
                return END
            if flow["cursor"] < len(flow["pending"]):
                return "ask_and_grade"
            if st.mode == "explore" and len(st.steps) < st.budget.max_steps:
                return "plan"
            return END

        def ask(flow: Flow):
            i = flow["cursor"]
            self.ask_and_grade(st, flow["pending"][i])
            return {"cursor": i + 1}

        def plan(flow: Flow):
            text = self.state_text(st)
            step = self.planner.next(text)
            done = self._done_before(st, step)
            if (
                done is not None
            ):  # 같은 행동 · 같은 대상 반복 (12/22 E2p2: follow_reference 3번 같은 결과)
                note = (
                    f"\n(방금 고른 {step['action']}({step.get('target', '')})는 이미 했어요: "
                    f"결과 '{(done.get('result') or '')[:80]}'. 다른 행동을 고르세요)"
                )
                again = self.planner.next(text + note, exclude={step["action"]})
                again["retriedFrom"] = step["action"]
                step = again
            step["at"] = len(st.items)
            st.steps.append(step)
            self.store.event(st.run_id, "decide", **step)
            return {"step": step}

        def action(flow: Flow):
            return "finish" if self._stopping() else flow["step"]["action"]

        def probe(flow: Flow):
            pending = self._probes(st, flow["step"])
            self.store.save(st)
            return {"pending": pending, "cursor": 0}

        def recheck(flow: Flow):
            pending = self._recheck(st, flow["step"])
            self.store.save(st)
            return {"pending": pending, "cursor": 0}

        def follow(flow: Flow):
            step = flow["step"]
            got = []
            for p in self._pages_for_target(st, step.get("target", "")):
                for r in self.lib.follow_references(p):
                    st.evidence.setdefault(r["chunk_id"], r["text"])
                    got.append(f"{r['ref']}→{r['chunk_id']}")
            step["result"] = ", ".join(got) or "참조 없음"
            self.store.save(st)
            return {"step": step}

        def search(flow: Flow):
            step = flow["step"]
            hits = self.lib.iterative(step.get("focus") or step.get("target", ""), k=3)
            for h in hits:
                st.evidence.setdefault(h["chunk_id"], h["text"])
            step["result"] = ", ".join(h["chunk_id"] for h in hits) or "없음"
            self.store.save(st)
            return {"step": step}

        graph = StateGraph(Flow)
        graph.add_node("prepare", prepare)
        graph.add_node("ask_and_grade", ask)
        graph.add_node("plan", plan)
        graph.add_node("probe", probe)
        graph.add_node("probe_paraphrase", recheck)
        graph.add_node("follow_reference", follow)
        graph.add_node("search_evidence", search)
        graph.add_edge(START, "prepare")
        graph.add_conditional_edges(
            "plan",
            action,
            {
                "probe_boundary": "probe",
                "probe_exception": "probe",
                "probe_similar": "probe",
                "probe_table_row": "probe",
                "probe_paraphrase": "probe_paraphrase",
                "follow_reference": "follow_reference",
                "search_evidence": "search_evidence",
                "finish": END,
            },
        )
        for node in (
            "prepare",
            "ask_and_grade",
            "probe",
            "probe_paraphrase",
            "follow_reference",
            "search_evidence",
        ):
            graph.add_conditional_edges(node, route, ["ask_and_grade", "plan", END])
        return graph.compile()

    def _probes(self, st: RunState, step: dict) -> list[Item]:
        parent = step.get("target", "")
        pages = (
            self._similar_pages(st, step)
            if step["action"] == "probe_similar"
            else self._pages_for_target(st, parent)
        )
        if not pages:
            step["result"] = "근거 없음"
            return []
        focus = step.get("focus", "")
        if step["action"] == "probe_table_row":
            tables = [t for p in pages for t in parse_tables(p.get("text", ""))]
            if not tables:
                step["result"] = "표 없음"
                return []
            lines = [
                f"- {t['title'] or '(제목 없음)'} | 열: {' / '.join(t['header'])} | 행: "
                + " ; ".join(" ".join(r[:2]) for r in t["rows"][:8])
                for t in tables[:3]
            ]
            focus = "\n".join([focus, "표:", *lines])
        probes, dropped = make_probes(
            self.probe_chat,
            pages,
            focus,
            KIND_OF[step["action"]],
            st.asked(),
            n=min(3, self.budget_left(st)),
            personas=self._next_personas(st, min(3, self.budget_left(st))),
        )
        # 2단계: 문서 말로 만든 질문을 사용자 말로 바꿈 (의도한 답 · 인용 그대로).
        # 질문마다 페르소나(누가 묻는지)를 가중치대로 돌아가며 붙여 그 사람의 상황 · 말투로
        self._assign_personas(st, probes)
        probes = paraphrase(self.probe_chat, probes, self.probe_level)
        # 봇에게 묻기 전에 '답할 수 있는 질문'인지 거른다 (vet.py). 버린 질문은 오류 수에 안 들어감
        kept, rejected = [], []
        for p in probes:
            # 내용이 같은 질문은 표현이 달라도 버림 (이미 물은 것 + 이번에 남긴 것)
            batch = [
                Item(
                    f"(이번 {j + 1})",
                    q["question"],
                    q["kind"],
                    intended=q["intended_answer"],
                    chunk_id=q["chunkId"],
                )
                for j, q in enumerate(kept)
            ]
            dup = duplicate_of(p, st.items + batch)
            why = (
                f"이미 물은 질문과 같은 내용 ({dup})"
                if dup
                else vet(p, self.lib, self.h)
            )
            (rejected.append({**p, "why": why}) if why else kept.append(p))
        probes = kept
        step["result"] = (
            f"질문 {len(probes)}개 (버림 {len(dropped)} · 검증 탈락 {len(rejected)})"
        )
        self.store.event(
            st.run_id, "probes", made=probes, dropped=dropped, rejected=rejected
        )
        return [
            Item(
                f"P{i:03d}",
                p["question"],
                p["kind"],
                parent=parent,
                intended=p["intended_answer"],
                intended_quote=p["quote"],
                chunk_id=p["chunkId"],
                level=p.get("level", ""),
                persona=(p.get("persona") or {}).get("name", ""),
                skill=p.get("skill")
                or ("질의 구성" if p.get("kind") == "table_row" else ""),
            )
            for i, p in enumerate(probes, len(st.items) + 1)
        ]

    def _personas(self, st: RunState) -> list[dict]:
        if not st.personas:
            st.personas = normalize([])
        return st.personas

    def _used(self, st: RunState) -> dict[str, int]:
        used: dict[str, int] = {}
        for i in st.items:
            if i.persona:
                used[i.persona] = used.get(i.persona, 0) + 1
        return used

    def _next_personas(self, st: RunState, n: int) -> list[dict]:
        """다음 n개 질문을 물을 사람 (출제 때 넘김, agent.probe v1.2). 가중치 차례, 같은 입력이면 같은 순서."""
        people, used, out = self._personas(st), self._used(st), []
        for _ in range(max(0, n)):
            who = pick(people, used)
            used[who["name"]] = used.get(who["name"], 0) + 1
            out.append(who)
        return out

    def _assign_personas(self, st: RunState, probes: list[dict]):
        """출제 때 사람이 안 정해진 질문만 차례로 채운다 (이미 물은 질문 · 이번에 정해진 질문을 세어서)."""
        people, used = self._personas(st), self._used(st)
        for p in probes:
            if p.get("persona"):
                n = p["persona"]["name"]
                used[n] = used.get(n, 0) + 1
        for p in probes:
            if not p.get("persona"):
                who = pick(people, used)
                used[who["name"]] = used.get(who["name"], 0) + 1
                p["persona"] = who

    def _similar_pages(self, st: RunState, step: dict) -> list[dict]:
        """probe_similar: 약점이 나온 쪽과 이미 찌른 쪽은 빼고, 같은 버릇이 나올 만한 **다른 조항**을 찾는다 (12/22).
        E2에서 약점 쪽을 그대로 넘겨 같은 규칙만 반복해 물었음 (P004 ≈ P007 · P005 ≈ P006 ≈ P009)."""
        t = step.get("target", "")
        f = next((f for f in st.findings if f.fid == t), None)
        its = [i for i in st.items if (f and i.qid in f.items) or i.qid == t]
        skip = set(f.chunk_ids if f else [])
        skip |= {i.chunk_id for i in st.items if i.chunk_id}
        query = [step.get("focus", ""), f.kind if f else ""]
        for i in its[:3]:
            skip.add((i.verdict.get("a") or {}).get("chunkId", ""))
            query.append((i.verdict.get("a") or {}).get("evidence") or i.intended_quote)
        hits = self.lib.hybrid(" ".join(q for q in query if q), 12)
        pages = [
            self.lib.get(h["chunk_id"]) for h in hits if h["chunk_id"] not in skip
        ][:3]
        if its and pages:
            ex = its[0]
            step["focus"] = (
                f"{step.get('focus', '')}\n찾은 약점: {f.kind if f else ''} — 예: '{ex.question}' → 봇 '{fence(' '.join((ex.answer or '').split())[:60])}'. "
                "이 쪽들에서 같은 종류의 실수를 할 만한 다른 조항을 골라 물으세요."
            ).strip()
        return pages

    def _recheck(self, st: RunState, step: dict) -> list[Item]:
        """probe_paraphrase: 틀린 질문 하나를 내용 그대로, 말투만 바꿔 다시 묻기 (약점 후보 확인).
        target = 질문 id 또는 약점 id(그 약점의 첫 질문). 의도한 답 · 근거 쪽은 원래 질문 것을 그대로 씀."""
        t = step.get("target", "")
        f = next((f for f in st.findings if f.fid == t), None)
        qid = f.items[0] if f else t
        it = next((i for i in st.items if i.qid == qid), None)
        if it is None:
            step["result"] = "대상 질문 없음"
            return []
        level = "L1" if it.level in ("", "L2", "L3") else "L2"
        who = next((p for p in self._personas(st) if p["name"] == it.persona), None)
        got = paraphrase(
            self.probe_chat,
            [
                {
                    "question": it.question,
                    "intended_answer": it.intended or "",
                    **({"persona": who} if who else {}),
                }
            ],
            level,
        )[0]["question"]
        asked = {re.sub(r"[\s?.!,·]", "", q) for q in st.asked()}
        sim = similarity(got, it.question)
        why = (
            "말이 안 바뀜"
            if got.strip() == it.question.strip()
            else f"말이 거의 안 바뀜 (겹침 {sim:.2f})"
            if sim > RECHECK_MAX_SIM or re.sub(r"[\s?.!,·]", "", got) in asked
            else (f"질문만으로 안 읽힘: '{w}'" if (w := standalone_issue(got)) else "")
        )
        self.store.event(
            st.run_id, "recheck", of=it.qid, question=got, level=level, rejected=why
        )
        if why:
            step["result"] = f"다시 묻기 안 함 ({why})"
            return []
        step["result"] = f"{it.qid}를 {level} 말투로 다시 물음"
        return [
            Item(
                f"P{len(st.items) + 1:03d}",
                got,
                "paraphrase",
                parent=it.qid,
                intended=it.intended,
                intended_quote=it.intended_quote,
                chunk_id=it.chunk_id,
                clarify_with=it.clarify_with,
                level=level,
                persona=it.persona,
                skill=intent.ROBUSTNESS,  # 같은 뜻을 말투만 바꿔 다시 물음 (진단용, 다중 질의 아님)
            )
        ]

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
            personas=self._next_personas(st, n),
        )
        # 문서로 만든 시드도 탐색 질문처럼 페르소나 · 사용자 말로 (12/22). 출제 쪽 · 의도한 답은 남김
        self._assign_personas(st, probes)
        probes = paraphrase(self.probe_chat, probes, self.probe_level)
        self.store.event(st.run_id, "seeds", made=probes)
        return [
            {
                "id": f"S{i + 1:03d}",
                "text": p["question"],
                "intended": p.get("intended_answer", ""),
                "intended_quote": p.get("quote", ""),
                "chunk_id": p.get("chunkId", ""),
                "level": p.get("level", ""),
                "persona": (p.get("persona") or {}).get("name", ""),
                "skill": p.get("skill", ""),
            }
            for i, p in enumerate(probes)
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
                # 다시 채점 · 회귀에서도 같은 기준이 되도록 (12/22 Astra 검토): 부모 · 출제 쪽 · 말투
                "parent": i.parent,
                "intended_quote": i.intended_quote,
                "chunk_id": i.chunk_id,
                "level": i.level,
                "persona": i.persona,
                "skill": i.skill,
                "finding": next((f.fid for f in st.findings if i.qid in f.items), ""),
            }
            for i in keep
        ]
        suite = {
            "suite_id": f"suite-{st.run_id}",
            "from_run": st.run_id,
            "personas": st.personas,
            "questions": qs,
            "hash": suite_hash(qs),
        }
        self.store.write(st.run_id, "suite.json", suite)
        return suite


def _same_text(a: str | None, b: str | None) -> bool:
    """띄어쓰기 · 문장부호만 다르면 같은 답. 숫자 사이 점(1.5)은 남김 (1.5일 ≠ 15일)."""
    x, y = (re.sub(r"(?<!\d)\.|\.(?!\d)|[\s,!?·]", "", t or "") for t in (a, b))
    return bool(x) and x == y


def _item_from(d: dict) -> Item:
    """저장된 질문 칸(dict) → Item. 예전 실행에 없는 칸은 기본값."""
    return Item(**{f.name: d[f.name] for f in fields(Item) if f.name in d})


def _clarified_from_turns(turns: list) -> str:
    """예전 실행(clarified 칸 없음): 봇이 되물은 뒤 MARKER가 준 말. '조건이 다 있어요'는 조건 아님."""
    from connect.clarify import NO_CONDITION

    for prev, cur in zip(turns, turns[1:]):
        if (
            prev.get("role") == "bot"
            and prev.get("clarify")
            and cur.get("role") == "marker"
        ):
            t = (cur.get("text") or "").strip()
            return "" if t == NO_CONDITION else t
    return ""


def item_dict(i: Item) -> dict:
    return asdict(i)


__all__ = ["Runner", "page_block", "item_dict"]
