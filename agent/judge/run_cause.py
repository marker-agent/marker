"""왜 틀렸나 (#358)를 명령 하나로: 채점이 끝난 답 파일을 받아 1단계(코드) → 2단계(에이전트)로 원인을 적는다.

    # 1단계만 (AI 안 부름)
    uv run python -m judge.run_cause --answers a.jsonl --verdicts v.jsonl --out cause.jsonl
    # 2단계까지. 먼저 --dry-run으로 몇 개가 넘어가는지와 최대 비용을 본다
    uv run python -m judge.run_cause --answers a.jsonl --verdicts v.jsonl --out cause.jsonl \\
        --pdf 문서폴더 --model gpt-5.4-mini --temperature none --reasoning-effort low --price-in 0.75 --price-out 4.5

--bot 설정 파일을 주면 에이전트가 정답 원문을 주고 봇에게 다시 물을 수 있다 (답 하나에 한 번).
--max-usd를 넘으면 남은 답은 1단계 결과 그대로 두고 멈춘다. 단가(--price-in · --price-out)가 있어야 셀 수 있다.
"""

from __future__ import annotations

import argparse
import json
import time
from collections import Counter
from pathlib import Path

from judge.cause import find_causes
from judge.cause_agent import MAX_TOOLS, PROMPTS, investigate
from judge.llm import CachedChat, LLMFatal, LLMUnavailable, OpenAIChat
from judge.run_m0 import load_answers
from judge.run_m1 import ids, load_done

# --dry-run의 어림값: 부를 때마다 앞 결과가 쌓이므로 도구를 끝까지 쓴 경우로 넉넉히 잡는다
_IN_PER_ANSWER, _OUT_PER_ANSWER = 60_000, 3_000


def pair(answers: list[dict], verdicts: list[dict]) -> list[tuple[dict, dict]]:
    """(답, 판정) 짝. 판정이 없는 답은 뺀다."""
    by = {ids(v): v for v in verdicts}
    return [(a, by[ids(a)]) for a in answers if ids(a) in by]


def cost(usage: dict, price_in, price_out) -> float | None:
    if price_in is None or price_out is None:
        return None
    return (
        usage["inputTokens"] * price_in + usage["outputTokens"] * price_out
    ) / 1_000_000


def run(
    pairs: list[tuple[dict, dict]],
    *,
    chat=None,
    index=None,
    ask_bot=None,
    full_sources: bool = False,
    max_tools: int = MAX_TOOLS,
    limit: int | None = None,
    price_in: float | None = None,
    price_out: float | None = None,
    max_usd: float | None = None,
) -> tuple[list[dict], dict]:
    """(원인 줄 목록, 요약). chat이 없으면 1단계만. limit은 에이전트에 보낼 답 수."""
    first = find_causes(
        [a for a, _ in pairs], [v for _, v in pairs], full_sources=full_sources
    )
    rows, spent, sent, stopped = [], 0.0, 0, None
    for (a, v), f in zip(pairs, first, strict=True):
        if f is None:
            continue
        row = {"by": "code", **f}
        if limit is not None and sent >= limit and stopped is None:
            stopped = f"에이전트에 {limit}개까지만 보냄"
        if max_usd is not None and spent >= max_usd and stopped is None:
            stopped = f"비용 한도 ${max_usd}에 닿음"
        if chat and f["next"] == "agent" and stopped is None:
            sent += 1
            t0 = time.perf_counter()
            try:
                row = investigate(
                    a,
                    v,
                    f,
                    chat=chat,
                    index=index,
                    ask_bot=ask_bot,
                    full_sources=full_sources,
                    max_tools=max_tools,
                )
                row["seconds"] = round(time.perf_counter() - t0, 1)
                row["usd"] = cost(row["usage"], price_in, price_out)
                spent += row["usd"] or 0.0
            except LLMUnavailable as e:  # 이 답만 1단계 결과로 둔다
                row["error"] = str(e)[:200]
            except LLMFatal as e:
                row["error"] = str(e)[:200]
                stopped = f"멈춤: {e}"
        qid, bot, version = ids(a)
        rows.append(
            {
                "questionId": qid,
                "botName": bot,
                "botVersion": version,
                "verdict": v["verdict"],
                **row,
            }
        )
    agent = [r for r in rows if r["by"] == "agent"]
    summary = {
        "answers": len(pairs),
        "wrong": len(rows),
        "byCode": sum(r["by"] == "code" and r["next"] == "done" for r in rows),
        "byAgent": len(agent),
        "leftForAgent": sum(r["next"] == "agent" for r in rows),
        "human": sum(r["next"] == "human" for r in rows),
        "causes": dict(Counter(r["cause"] for r in rows)),
        "toolsPerAnswer": dict(
            sorted(Counter(r["usage"]["tools"] for r in agent).items())
        ),
        "usd": round(spent, 4)
        if price_in is not None and price_out is not None
        else None,
        "stopped": stopped,
        "prompts": PROMPTS if agent else {},
    }
    return rows, summary


def bot_asker(config: Path):
    from connect.http_bot import BotError, ask
    from connect.run_ask import load_bot

    bot = load_bot(config)

    def ask_bot(text: str) -> str | None:
        try:
            return ask(bot, text)["answer"]
        except BotError:
            return None

    return ask_bot


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    p.add_argument("--answers", type=Path, required=True)
    p.add_argument("--verdicts", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--model", help="주면 2단계(에이전트)까지")
    p.add_argument("--pdf", nargs="+", help="원문 PDF 파일이나 폴더 (2단계에 필요)")
    p.add_argument("--bot", type=Path, help="봇 설정 JSON. 주면 다시 묻기를 쓸 수 있음")
    p.add_argument(
        "--full-sources", action="store_true", help="본 글을 전부 주는 봇일 때만"
    )
    p.add_argument("--max-tools", type=int, default=MAX_TOOLS)
    p.add_argument("--limit", type=int, help="에이전트에 보낼 답 수")
    p.add_argument("--max-usd", type=float)
    p.add_argument("--price-in", type=float, help="USD / 100만 토큰")
    p.add_argument("--price-out", type=float)
    p.add_argument("--temperature", default="0", help="못 받는 모델이면 none")
    p.add_argument("--reasoning-effort")
    p.add_argument("--no-cache", action="store_true")
    p.add_argument("--dry-run", action="store_true", help="AI를 부르지 않고 어림만")
    a = p.parse_args(argv)
    if a.max_usd is not None and (a.price_in is None or a.price_out is None):
        p.error("--max-usd는 --price-in · --price-out과 같이 써요")
    if a.model and not a.pdf:
        p.error("--model을 쓰려면 --pdf가 필요해요")

    answers = load_answers(a.answers)
    pairs = pair(answers, load_done(a.verdicts))
    if len(pairs) < len(answers):
        print(f"판정이 없는 답 {len(answers) - len(pairs)}개는 뺐어요")
    if not pairs:
        print("멈춤: 답과 판정의 질문 번호 · 봇 · 버전이 하나도 안 맞아요")
        return 2
    kw = {"full_sources": a.full_sources}
    if a.dry_run:
        _, summary = run(pairs, **kw)
        n = min(summary["leftForAgent"], a.limit or summary["leftForAgent"])
        usage = {"inputTokens": n * _IN_PER_ANSWER, "outputTokens": n * _OUT_PER_ANSWER}
        usd = cost(usage, a.price_in, a.price_out)
        print(json.dumps(summary, ensure_ascii=False, indent=2))
        print(f"에이전트로 갈 답 {n}개" + (f" · 많아야 약 ${usd:.2f}" if usd else ""))
        return 0
    if a.model:
        from dotenv import find_dotenv, load_dotenv
        from evidence.index import EvidenceIndex
        from evidence.search import load_pages

        load_dotenv(find_dotenv(usecwd=True))
        chat = OpenAIChat(
            a.model,
            temperature=None
            if a.temperature.lower() == "none"
            else float(a.temperature),
            reasoning_effort=a.reasoning_effort,
        )
        if not a.no_cache:
            chat = CachedChat(chat, a.out.with_name(a.out.stem + ".cache.jsonl"))
        kw |= {
            "chat": chat,
            "index": EvidenceIndex(load_pages(a.pdf)),
            "ask_bot": bot_asker(a.bot) if a.bot else None,
            "max_tools": a.max_tools,
            "limit": a.limit,
            "price_in": a.price_in,
            "price_out": a.price_out,
            "max_usd": a.max_usd,
        }
    rows, summary = run(pairs, **kw)
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(
        "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows),
        encoding="utf-8",
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
