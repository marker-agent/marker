"""실행 상태와 저장. 실행 하나 = runs/<run_id>/ 폴더 하나.

    state.json    지금 상태 (진행 · 예산 · 질문 · 판정 · 약점 · Agent 판단 기록)
    events.jsonl  한 줄에 사건 하나 (Agent가 무엇을 왜 했는지 그대로 남김 → 재현 · 설명용)
    report.json   끝난 뒤 리포트
    suite.json    Explore에서 찾은 약점으로 만든 회귀 시험지 (Regression 입력)

Agent의 판단은 LLM이라 매번 다를 수 있어서, 판단과 그 이유를 전부 events에 남긴다.
"""

from __future__ import annotations

import hashlib
import json
import threading
import time
import uuid
from dataclasses import asdict, dataclass, field
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

BAD = {"partial", "contradiction", "hallucination", "missed"}


@dataclass
class Budget:
    max_questions: int = 20  # 봇에게 보낼 질문 수 (시드 포함)
    max_steps: int = 30  # Agent 판단 횟수
    max_usd: float = 1.0  # MARKER LLM 비용


@dataclass
class Item:
    """질문 하나와 그 결과."""

    qid: str
    question: str
    origin: str  # seed · boundary · exception · similar · suite
    parent: str = ""  # 이 질문을 낳은 약점 · 질문 id
    intended: str = ""  # 탐색 질문을 만들 때 원문 기준으로 의도한 답
    intended_quote: str = ""
    chunk_id: str = ""
    # 근거 조각 전부 (chunk_id는 첫 근거). 문서 간 문항을 감사할 때 두 문서를 다 보여 주려고 (12/29)
    chunk_ids: list = field(default_factory=list)
    clarify_with: str = ""
    level: str = ""  # 질문 말투 (probes.LEVELS, 시드는 "")
    # 봇이 되물어서 MARKER가 준 조건 (없으면 "") — 다시 채점할 때 그대로 씀
    clarified: str = ""
    persona: str = ""  # 누가 묻는 질문인지 (페르소나 이름, agentic.personas)
    clarify_count: int = 0  # 봇이 되물은 횟수 (0~3, 봇 비교용)
    skill: str = ""  # 시험할 능력 = 질의 유형 (출제 의도 카드, agentic.intent.SKILLS)
    # 12/28 최종 구조: 멀티턴 · 강건성 · 리포트용
    prelude: list = field(
        default_factory=list
    )  # 이 질문 앞에 같은 대화로 먼저 보낼 말 (멀티턴)
    grade_question: str = ""  # 채점할 때 쓸 질문 (멀티턴 두 번째 턴은 앞 맥락을 합친 질문), 없으면 question
    topic: str = ""  # 위키 주제 id
    latency_ms: int = 0
    answer: str | None = None
    turns: list = field(default_factory=list)
    verdict: dict = field(default_factory=dict)  # harness 결과
    error: str = ""
    bot_failed: bool = False  # error가 봇 쪽 실패인지 (아니면 MARKER가 채점을 못 한 것)


@dataclass
class Finding:
    """찾은 약점 하나 (틀린 답 하나 이상으로 뒷받침)."""

    fid: str
    kind: str  # 판정 원인 묶음 (예: 값의 방향이 다름, 다른 조건을 섞음, 필수 누락, 근거 밖 단정, 거절)
    summary: str
    items: list[str] = field(default_factory=list)
    chunk_ids: list[str] = field(default_factory=list)
    # candidate: 한 번 틀림 / confirmed: 같은 원인으로 두 번 이상 틀렸거나, 말투를 바꿔 다시 물어도 틀림 (12/21)
    status: str = "candidate"
    notes: list[str] = field(
        default_factory=list
    )  # 확인 · 반대 증거 기록 ("P005: 말을 바꾸니 맞힘")


def bare_url(url: str) -> str:
    """저장해도 되는 주소: `?` 뒤(api_key= 등)와 아이디:비밀번호@ 를 뺀 것."""
    p = urlsplit(url)
    return urlunsplit((p.scheme, p.netloc.rpartition("@")[2], p.path, "", ""))


@dataclass
class RunState:
    run_id: str
    mode: str  # explore · regression
    bot: dict
    budget: Budget
    status: str = "queued"  # queued · running · done · failed · stopped
    started: float = 0.0
    ended: float = 0.0
    items: list[Item] = field(default_factory=list)
    findings: list[Finding] = field(default_factory=list)
    steps: list[dict] = field(default_factory=list)  # Agent 판단 기록
    evidence: dict = field(
        default_factory=dict
    )  # chunk_id → 쪽 글 (Agent가 더 모은 근거)
    usage: dict = field(default_factory=dict)
    suite_id: str = ""
    suite_hash: str = ""
    error: str = ""
    regraded_from: str = ""  # regrade: 봇 답을 가져온 실행 id
    personas: list = field(
        default_factory=list
    )  # 정리된 페르소나 목록 (personas.normalize)

    def asked(self) -> list[str]:
        return [i.question for i in self.items]

    def wrong(self) -> list[Item]:
        return [i for i in self.items if i.verdict.get("verdict") in BAD]

    def to_dict(self) -> dict:
        d = asdict(self)
        d["bot"] = {
            k: v for k, v in self.bot.items() if k in ("name", "version", "url")
        }  # 키 · 헤더는 저장 안 함
        if d["bot"].get("url"):
            d["bot"]["url"] = bare_url(d["bot"]["url"])
        return d


def new_run_id(prefix: str = "run") -> str:
    return f"{prefix}-{time.strftime('%m%d-%H%M%S')}-{uuid.uuid4().hex[:4]}"


class Store:
    """runs 폴더 읽고 쓰기. 같은 실행을 여러 스레드가 고쳐도 파일이 깨지지 않게 잠금."""

    def __init__(self, root: str | Path):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()

    def dir(self, run_id: str) -> Path:
        d = self.root / run_id
        d.mkdir(parents=True, exist_ok=True)
        return d

    def save(self, st: RunState):
        with self._lock:
            p = self.dir(st.run_id) / "state.json"
            tmp = p.with_suffix(".tmp")
            tmp.write_text(
                json.dumps(st.to_dict(), ensure_ascii=False, indent=1), encoding="utf-8"
            )
            tmp.replace(p)

    def event(self, run_id: str, kind: str, **data):
        with self._lock:
            with (self.dir(run_id) / "events.jsonl").open("a", encoding="utf-8") as fp:
                fp.write(
                    json.dumps(
                        {"t": round(time.time(), 2), "kind": kind, **data},
                        ensure_ascii=False,
                    )
                    + "\n"
                )

    def load(self, run_id: str) -> dict:
        p = self.root / run_id / "state.json"
        if not p.exists():
            raise FileNotFoundError(f"실행 {run_id}이 없어요")
        return json.loads(p.read_text(encoding="utf-8"))

    def events(self, run_id: str) -> list[dict]:
        p = self.root / run_id / "events.jsonl"
        return (
            [
                json.loads(x)
                for x in p.read_text(encoding="utf-8").splitlines()
                if x.strip()
            ]
            if p.exists()
            else []
        )

    def write(self, run_id: str, name: str, data):
        (self.dir(run_id) / name).write_text(
            json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8"
        )

    def list(self) -> list[str]:
        return sorted(
            p.name for p in self.root.iterdir() if (p / "state.json").exists()
        )


def suite_hash(questions: list[dict]) -> str:
    """시험지 내용 확인값. 같은 질문 · 조건이면 같은 값 → 비교할 수 있는 실행인지 판단."""
    core = [
        {k: q.get(k, "") for k in ("qid", "question", "clarify_with")}
        for q in questions
    ]
    return (
        "sha256:"
        + hashlib.sha256(
            json.dumps(core, ensure_ascii=False, sort_keys=True).encode()
        ).hexdigest()[:16]
    )
