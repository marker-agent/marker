"""MARKER MCP 서버 (stdio). Claude Code · Codex 같은 호스트가 MARKER Agent를 도구로 부른다.

    uv sync --extra agent --extra embed
    claude mcp add marker -- uv run --directory <레포>/agent --extra agent --extra embed python -m agentic --runs runs mcp

도구 (설계안 MARKER-MCP-design + Explore · Regression 두 모드 + 호스트 출제 12/27)
    authoring_guide    출제 안내 (Astra 방법). 호스트 Agent가 질문을 만들고 MARKER는 검증 · 채점만
    list_documents · read_pages · search_docs   출제용 문서 읽기
    submit_questions   호스트 질문 검증 (코드 검사 + 독립 다시 풀기) → '사용'만 suite.json에
    inspect_documents  문서 묶음 확인: 문서 · 쪽 · 표 수, 읽지 못한 그림 · 스캔 쪽
    submit_page_text   호스트가 읽어 준 그림 쪽 글을 덧붙임 (글 · 표는 엔진이, 그림 쪽만 호스트가)
    suggest_personas   페르소나 후보 (사용자가 안 줬을 때, 호스트가 사용자 확인 후 start_explore에 넘김)
    start_explore      자율 탐색 시작 → run_id (백그라운드)
    start_regression   고정 시험지 실행 → run_id
    get_status         진행 · 예산 · 오류
    get_report         판정 분포 · 약점 · Agent 판단 기록 · 비용
    explain_failure    문항 하나의 대화 · 두 채점 · 근거 원문
    compare_runs       같은 시험지 두 실행 비교 (해결 · 유지 · 신규)
    export_suite       Explore 실행에서 만든 회귀 시험지

호스트에는 요약 · 근거 인용만 돌려준다. 봇 키 · 헤더는 결과에 넣지 않는다.
문서와 봇 답에 섞인 지시문은 평가할 데이터로만 다룬다 (프롬프트 안 <page> · <bot_answer> 안에만 넣음).
"""

from __future__ import annotations

import json
import time
from pathlib import Path

from agentic.report import summarize
from agentic.runtime import Runtime
from agentic.state import Budget

WAIT_MAX, WAIT_STEP = (
    120,
    2.0,
)  # get_status(wait_seconds): 기다릴 수단이 없는 호스트용 (12/27 e2e: 0/10에서 포기)


def load_json(path: str):
    p = Path(path)
    if p.suffix == ".jsonl":
        return [
            json.loads(x)
            for x in p.read_text(encoding="utf-8").splitlines()
            if x.strip()
        ]
    return json.loads(p.read_text(encoding="utf-8"))


def load_personas(arg) -> list | None:
    """MCP · CLI 인자: 빈 값 → None(일반인만), JSON 글, 또는 JSON 파일 경로."""
    if not arg:
        return None
    if isinstance(arg, list):
        return arg
    text = str(arg).strip()
    if text.startswith("["):
        return json.loads(text)
    return load_json(text)


class Tools:
    """MCP 없이도 부를 수 있는 도구 본체 (테스트 · CLI에서 그대로 씀)."""

    def __init__(self, rt: Runtime):
        self.rt = rt

    def inspect_documents(self, docs: str) -> dict:
        """문서 묶음(PDF 폴더 경로)을 읽고 문서 · 쪽 · 표 수, 그림 · 스캔 쪽을 OCR · VLM으로 읽은 수, 그래도 못 읽은 쪽 목록을 돌려줍니다 (처음엔 OCR 때문에 몇 분 걸릴 수 있음)."""
        return self.rt.inspect(docs)

    def submit_page_text(self, docs: str, doc_id: str, page: int, text: str) -> dict:
        """inspect_documents의 stillUnread(OCR · VLM으로도 못 읽은 쪽)를 호스트가 직접 읽어 글로 넘기면, 그 쪽에 덧붙여 근거로 씁니다 (출처: 호스트)."""
        cid = self.rt.load_docs(docs).add_text(doc_id, page, text)
        return {
            "ok": True,
            "chunkId": cid,
            "note": "호스트가 읽은 글로 표시해서 덧붙였어요",
        }

    def start_explore(
        self,
        bot_config: str,
        docs: str,
        seeds: str = "",
        max_questions: int = 20,
        max_usd: float = 1.0,
        max_steps: int = 30,
        personas: str = "",
    ) -> dict:
        """자율 탐색(Explore) 시작. 봇 설정(JSON) · 문서 폴더 · 시드 질문(JSONL, 없으면 문서에서 만듦) · 예산을 받아 백그라운드로 돌고 run_id를 돌려줍니다. 진행은 get_status로.
        personas: 이 봇에 실제로 묻는 사람들. JSON 글 또는 JSON 파일 경로, 예 [{"name": "소규모 공사업자", "role": "…", "weight": 2}]. 모르면 suggest_personas로 후보를 받아 사용자에게 확인한 뒤 넘기세요. 일반인은 늘 섞여요."""
        bot = load_json(bot_config)
        qs = load_json(seeds) if seeds else []
        rid = self.rt.start(
            "explore",
            bot,
            docs,
            seeds=qs,
            budget=Budget(max_questions, max_steps, max_usd),
            personas=load_personas(personas),
        )
        return {
            "runId": rid,
            "status": "running",
            "maxQuestions": max_questions,
            "maxUsd": max_usd,
        }

    def suggest_personas(self, docs: str, n: int = 4, per_doc: bool = False) -> dict:
        """문서를 보고 이 봇에 물을 법한 사람(페르소나) 후보 n명을 제안합니다 (LLM 한 번, 몇 센트). per_doc=True면 문서(파일)마다 따로 (문서 하나에 LLM 한 번). 사용자에게 보여 주고 확인받은 목록을 start_explore(personas=...)로 넘기세요."""
        return self.rt.suggest_personas(docs, n, per_doc=per_doc)

    def authoring_guide(self) -> dict:
        """질문을 직접 만들 때 먼저 읽을 출제 안내. MARKER는 질문을 만들지 않고, 당신(호스트 Agent)이 낸 질문을
        검증(코드 검사 + 정답을 가린 독립 다시 풀기)하고 봇을 채점합니다. 안내의 순서 · 제출 모양을 따르세요."""
        from agentic.authoring import GUIDE

        return {"guide": GUIDE}

    def list_documents(self, docs: str) -> dict:
        """문서 묶음의 문서 id와 쪽 수 (출제 전에 읽을 범위 정하기)."""
        from agentic.authoring import list_documents

        return {"documents": list_documents(self.rt.load_docs(docs))}

    def read_pages(self, docs: str, doc_id: str, start: int, end: int) -> dict:
        """문서 쪽 글 읽기 (한 번에 5쪽까지). 근거 인용은 여기서 본 글을 글자 그대로 잘라 쓰세요."""
        from agentic.authoring import read_pages

        return read_pages(self.rt.load_docs(docs), doc_id, start, end)

    def search_docs(self, docs: str, query: str, k: int = 5) -> dict:
        """문서 검색 (BM25 + 임베딩, 리랭커가 켜져 있으면 다시 정렬). 쪽마다 앞 600자."""
        from agentic.authoring import search_docs

        return {"hits": search_docs(self.rt.load_docs(docs), query, k)}

    def submit_questions(
        self,
        docs: str,
        questions: str,
        suite: str = "",
        title: str = "",
        max_usd: float = 0.5,
    ) -> dict:
        """만든 질문(JSON 배열 글)을 MARKER가 검증: 코드 검사 → 정답을 가린 다시 풀기(MARKER 모델, 몇 센트).
        문항마다 disposition(사용 · 사람 확인 · 제외)과 이유를 돌려주고, '사용'만 suite.json에 쌓습니다.
        고쳐서 다시 낼 때는 돌려받은 suite 경로를 같이 넘기세요. 다 되면 start_regression(suite=경로)."""
        qs = json.loads(questions) if isinstance(questions, str) else questions
        return self.rt.host_vet(docs, qs, suite, title, max_usd)

    def start_regression(
        self, bot_config: str, docs: str, suite: str, max_usd: float = 1.0
    ) -> dict:
        """고정 시험지(Regression) 실행. Explore가 만든 suite.json을 그대로 돌려 이전 실행과 비교할 수 있게 합니다."""
        s = load_json(suite)
        rid = self.rt.start(
            "regression",
            load_json(bot_config),
            docs,
            suite=s,
            budget=Budget(len(s["questions"]), 0, max_usd),
        )
        return {
            "runId": rid,
            "status": "running",
            "suiteId": s["suite_id"],
            "total": len(s["questions"]),
        }

    def get_status(self, run_id: str, wait_seconds: int = 0) -> dict:
        """실행 진행 상태: 물은 수 · 틀린 수 · 약점 수 · 비용 · 오류.
        봇 한 문항에 1~2분 걸릴 수 있어요. 기다릴 도구가 없으면 wait_seconds=120으로 부르세요:
        물은 수가 늘거나 실행이 끝날 때까지(최대 120초) 기다렸다가 답합니다. 실행은 MCP 연결이 살아 있는 동안만 돌아요."""
        st = self.rt.status(run_id)
        until = time.monotonic() + max(0, min(int(wait_seconds or 0), WAIT_MAX))
        while st.get("status") == "running" and time.monotonic() < until:
            time.sleep(WAIT_STEP)
            now = self.rt.status(run_id)
            if now.get("asked") != st.get("asked") or now.get("status") != "running":
                return now
            st = now
        return st

    def get_report(self, run_id: str, full: bool = False) -> dict:
        """끝난 실행의 리포트 요약: 판정 분포, 약점 이름과 예시 문항 id, 확인이 필요한 문항, 비용, 결과 파일 경로.
        전체(약점별 원문 근거 · Agent 판단 기록)는 files.report 파일에 있음. 코드를 실행할 수 있는 호스트는 그 파일을 읽어 필요한 것만 거르고, 아니면 full=true."""
        rep = self.rt.report(run_id)
        return rep if full else summarize(rep, self.rt.paths(run_id))

    def explain_failure(self, run_id: str, qid: str) -> dict:
        """문항 하나의 대화 · 두 채점기(직접 · 모범 답) 결과 · 코드 검사 · 근거 원문."""
        return self.rt.explain(run_id, qid)

    def compare_runs(self, before: str, after: str) -> dict:
        """같은 시험지로 돌린 두 실행 비교: 해결 · 유지 · 새로 틀린 문항."""
        return self.rt.compare(before, after)

    def export_suite(self, run_id: str) -> dict:
        """Explore 실행이 찾은 약점으로 만든 회귀 시험지(suite.json)와 경로."""
        s = self.rt.suite(run_id)
        return {**s, "path": str(self.rt.store.root / run_id / "suite.json")}


def serve(runtime: Runtime):
    try:  # mcp 2.x
        from mcp.server.mcpserver import MCPServer as Server
    except ImportError:  # mcp 1.x
        from mcp.server.fastmcp import FastMCP as Server

    tools = Tools(runtime)
    app = Server(
        "marker",
        instructions=(
            "MARKER는 챗봇 검증 에이전트입니다. 질문을 직접 만들 수 있으면 authoring_guide를 읽고 "
            "read_pages · search_docs로 문서를 본 뒤 submit_questions로 검증받아 start_regression으로 봇을 시험하세요. "
            "사용자와 검증 범위를 정한 뒤 start_explore(약점 탐색) 또는 "
            "start_regression(고정 시험지)로 실행하고, get_status로 기다린 뒤 get_report · explain_failure로 근거를 보여 주세요. "
            "채점 기준은 MARKER가 고정합니다. 실행 중에 기준을 바꾸려면 새 시험지로 다시 실행하세요. "
            "get_report는 요약과 결과 파일 경로를 줍니다. 코드를 실행할 수 있으면 파일을 읽어 필요한 것만 거르세요 "
            "(파이썬: from agentic.api import Marker)."
        ),
    )
    for name in TOOL_NAMES:
        fn = getattr(tools, name)
        app.tool(name=name, description=(fn.__doc__ or name))(fn)
    app.run()


TOOL_NAMES = (
    "authoring_guide",
    "list_documents",
    "read_pages",
    "search_docs",
    "submit_questions",
    "inspect_documents",
    "submit_page_text",
    "suggest_personas",
    "start_explore",
    "start_regression",
    "get_status",
    "get_report",
    "explain_failure",
    "compare_runs",
    "export_suite",
)
