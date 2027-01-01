"""채점 엔진(agent/)을 부르는 곳. agent/ 코드는 고치지 않고 그대로 불러 쓴다.

agent/는 `agent` 폴더를 기준으로 import하게 짜여 있어서(connect · judge · pipeline),
처음 부를 때 그 폴더를 sys.path에 넣는다.
"""

from __future__ import annotations

import sys
from pathlib import Path

from server.config import get_settings

AGENT_DIR = Path(__file__).resolve().parent.parent / "agent"

# 지금 엔진이 채점할 수 있는 버전. 버전 고르기는 엔진이 지원해야 해서 아직 m0 하나
SUPPORTED_MARKER_VERSIONS = ("m0",)
# POST /api/runs에서 markerVersion을 안 보내면 쓰는 버전 (12/17: 사용자는 채점기 버전을 고르지 않고,
# 웹은 최종 버전만 씀). 최종 채점기가 나오면 여기를 m6로 바꾸는 자리
DEFAULT_MARKER_VERSION = "m0"
# MARKER 에이전트(agent/agentic)로 출제 · 채점한 평가에 적는 버전. Jev를 켜기로 정하면 여기만 m6로 바꾼다
AGENT_MARKER_VERSION = "m5"


def _load():
    if str(AGENT_DIR) not in sys.path:
        sys.path.insert(0, str(AGENT_DIR))
    from pipeline.run import run_pipeline

    return run_pipeline


def run_pipeline(bot: dict, questions: list[dict], out_dir: Path, **kw) -> dict:
    """agent/pipeline/run.py의 run_pipeline: 질문 전부 묻기 → m0 채점 → 결과 파일."""
    return _load()(bot, questions, out_dir, **kw)


# ---------- MARKER 에이전트 (작업자, server/evaluation.py) ----------


def agent_ready() -> bool:
    """질문마다 결과를 넘겨주는 에이전트가 이 코드에 들어 있나 (#364가 합쳐지기 전에는 False)."""
    return (AGENT_DIR / "agentic" / "results.py").is_file()


def run_agent(bot: dict, docs_dir: Path, out_dir: Path, on_result, should_stop) -> dict:
    """agent/agentic/runtime.py의 cycle: 출제 → 묻기 → 채점. 질문이 끝날 때마다 on_result(결과).

    질문 · LLM을 부르기 전마다 should_stop()을 물어보고, True면 agentic.llm.CycleStopped를 낸다.
    돌려주는 값은 cycle의 지표(metrics): cost.total, progress(단계마다 stage · planned · graded · why).
    """
    _use_agent()
    from agentic.runtime import Runtime

    runtime = Runtime(out_dir / "runs", use_embed=get_settings().agent_embed)
    got = runtime.cycle(
        bot,
        str(docs_dir),
        out_dir / "cycle",
        on_result=on_result,
        should_stop=should_stop,
        log=lambda _line: (
            None
        ),  # 진행 글에 에러 원문이 섞일 수 있어 서버 로그에 안 남긴다
    )
    return got["metrics"]


# ---------- 문서 처리 (작업자, server/documents.py) ----------


def _use_agent() -> None:
    if str(AGENT_DIR) not in sys.path:
        sys.path.insert(0, str(AGENT_DIR))


def read_pdf(path: Path) -> list[dict]:
    """agent/evidence/reader.py: 쪽마다 [{page, text, engine, …}]. PyMuPDF가 있으면 표까지, 없으면 pypdf."""
    _use_agent()
    from evidence.reader import read_pdf as read

    return read(path)


def split_text(text: str) -> list[str]:
    """agent/evidence/split.py: 근거 검색(evidence/index.py)이 임베딩할 때와 같은 크기로 자른다."""
    _use_agent()
    from evidence.index import PIECE_OVERLAP, PIECE_SIZE
    from evidence.split import split_text as split

    return split(text, PIECE_SIZE, PIECE_OVERLAP)


def load_embedder():
    """agent/evidence/embed.py: encode(글 목록) → 벡터, model_id. 모델은 엔진 기본값을 쓴다.

    만드는 것만으로는 모델 · torch를 읽지 않는다. encode부터 선택 설치 `embed`가 필요하다.
    """
    _use_agent()
    from evidence.embed import SentenceEmbedder

    return SentenceEmbedder()


# ---------- 연결 시험 (POST /api/bots/{botId}/test) ----------


class BotAskError(Exception):
    """봇에 한 번 묻기 실패. kind: config · bot_error · bad_response · unreachable.

    엔진 에러 원문은 넣지 않는다 (주소 · 헤더가 섞일 수 있음). status는 봇이 돌려준 HTTP 상태.
    """

    def __init__(self, kind: str, status: int | None = None):
        super().__init__(kind)
        self.kind = kind
        self.status = status


def _http_bot():
    if str(AGENT_DIR) not in sys.path:
        sys.path.insert(0, str(AGENT_DIR))
    from connect import http_bot

    return http_bot


def ask_once(bot: dict, text: str, env=None) -> dict:
    """agent/connect/http_bot.py의 ask로 질문 하나: {answer, llm, sources, latency_ms, attempts}.

    다시 묻기 사이에 기다리지 않는다 (연결 시험은 bot의 max_attempts를 1로 줘서 부름).
    """
    http_bot = _http_bot()
    try:
        return http_bot.ask(bot, text, sleep=lambda _s: None, env=env)
    except http_bot.BotConfigError:  # BotFatalError의 한 종류라 먼저
        raise BotAskError("config") from None
    except http_bot.BotFatalError as e:
        raise BotAskError("bot_error", e.status) from None
    except http_bot.BotBadResponseError:
        raise BotAskError("bad_response") from None
    except (http_bot.BotError, OSError, ValueError):
        raise BotAskError("unreachable") from None
