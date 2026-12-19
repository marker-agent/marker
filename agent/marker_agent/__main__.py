"""명령줄.

    uv run python -m marker_agent inspect --docs <PDF 폴더>
    uv run python -m marker_agent explore --bot <봇 설정.json> --docs <PDF 폴더> [--seeds 질문.jsonl] [--max-questions 20 --max-usd 1.0]
    uv run python -m marker_agent regression --bot <봇 설정.json> --docs <PDF 폴더> --suite runs/<run_id>/suite.json
    uv run python -m marker_agent report <run_id> | explain <run_id> <qid> | compare <이전> <새>
    uv run python -m marker_agent mcp [--runs runs] [--jev]

agent 폴더에서 실행하거나(--directory agent), PYTHONPATH에 agent를 넣어 주세요.
"""

from __future__ import annotations

import argparse
import json
import sys

from dotenv import load_dotenv

from marker_agent.mcp_server import Tools, load_json, serve
from marker_agent.runtime import Runtime
from marker_agent.state import Budget


def main(argv=None):
    load_dotenv()
    ap = argparse.ArgumentParser(
        prog="marker_agent",
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    ap.add_argument("--runs", default="runs")
    ap.add_argument(
        "--jev",
        action="store_true",
        help="Planner 빠른 결정에 Jev 쓰기 (JEV_API_KEY 필요)",
    )
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("inspect")
    s.add_argument("--docs", required=True)
    s = sub.add_parser("explore")
    s.add_argument("--bot", required=True)
    s.add_argument("--docs", required=True)
    s.add_argument("--seeds", default="")
    s.add_argument("--max-questions", type=int, default=20)
    s.add_argument("--max-steps", type=int, default=30)
    s.add_argument("--max-usd", type=float, default=1.0)
    s = sub.add_parser("regression")
    s.add_argument("--bot", required=True)
    s.add_argument("--docs", required=True)
    s.add_argument("--suite", required=True)
    s.add_argument("--max-usd", type=float, default=1.0)
    s = sub.add_parser("report")
    s.add_argument("run_id")
    s = sub.add_parser("explain")
    s.add_argument("run_id")
    s.add_argument("qid")
    s = sub.add_parser("compare")
    s.add_argument("before")
    s.add_argument("after")
    sub.add_parser("mcp")
    a = ap.parse_args(argv)

    if a.cmd == "mcp":
        return serve(a.runs, use_jev=a.jev)
    rt = Runtime(a.runs, use_jev=a.jev)
    t = Tools(rt)
    if a.cmd == "inspect":
        out = t.inspect_documents(a.docs)
    elif a.cmd == "explore":
        rid = rt.start(
            "explore",
            load_json(a.bot),
            a.docs,
            seeds=load_json(a.seeds) if a.seeds else [],
            budget=Budget(a.max_questions, a.max_steps, a.max_usd),
            background=False,
        )
        out = rt.report(rid)
    elif a.cmd == "regression":
        s = load_json(a.suite)
        rid = rt.start(
            "regression",
            load_json(a.bot),
            a.docs,
            suite=s,
            budget=Budget(len(s["questions"]), 0, a.max_usd),
            background=False,
        )
        out = rt.report(rid)
    elif a.cmd == "report":
        out = rt.report(a.run_id)
    elif a.cmd == "explain":
        out = rt.explain(a.run_id, a.qid)
    else:
        out = rt.compare(a.before, a.after)
    print(json.dumps(out, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    sys.exit(main())
