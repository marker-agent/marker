"""명령줄.

    uv run python -m agentic inspect --docs <PDF 폴더>
    uv run --extra embed python -m agentic explore --bot <봇 설정.json> --docs <PDF 폴더> [--seeds 질문.jsonl] [--personas 사람.json] [--max-questions 20 --max-usd 1.0]
    uv run python -m agentic graph --docs <PDF 폴더> --only PUB-D01,PUB-D05 --out-dir <폴더>   (문서 그래프 시제품)
    uv run python -m agentic personas --docs <PDF 폴더> [-n 4]   (페르소나 후보, 사용자 확인 뒤 --personas로)
    uv run --extra embed python -m agentic regression --bot <봇 설정.json> --docs <PDF 폴더> --suite runs/<run_id>/suite.json
    uv run --extra embed python -m agentic regrade <run_id> --docs <PDF 폴더> [--max-usd 1.0]   (봇 답 그대로, 채점만 다시)
    uv run python -m agentic report <run_id> | explain <run_id> <qid> | compare <이전> <새>
    uv run --extra agent --extra embed python -m agentic [--runs runs] [--jev] [--device cpu | --no-embed] mcp
        [--rerank [--rerank-model 모델]]   검색 후보 리랭크 (GPU 권장)
        [--jev-grade [--jev-threshold 0.8] [--jev-no-shadow]]   채점 1단계 Jev

agent 폴더에서 실행하거나(--directory agent), PYTHONPATH에 agent를 넣어 주세요.
"""

from __future__ import annotations

import argparse
import json
import sys

from dotenv import load_dotenv

from agentic.mcp_server import Tools, load_json, load_personas, serve
from agentic.runtime import Runtime
from agentic.state import Budget


def _by_doc(path: str):
    """personas --per-doc 결과 파일 → {문서: [페르소나]}."""
    if not path:
        return None
    d = load_json(path)
    return d.get("byDoc", d) if isinstance(d, dict) else None


def main(argv=None):
    load_dotenv()
    ap = argparse.ArgumentParser(
        prog="agentic",
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    ap.add_argument("--runs", default="runs")
    search = ap.add_mutually_exclusive_group()
    search.add_argument("--no-embed", action="store_true", help="BM25만 사용")
    search.add_argument(
        "--device", help="BGE-m3-ko 실행 장치 (cpu, cuda 등, 기본 자동)"
    )
    ap.add_argument(
        "--jev",
        action="store_true",
        help="Planner 빠른 결정에 Jev 쓰기 (JEV_API_KEY 필요)",
    )
    ap.add_argument(
        "--rerank",
        action="store_true",
        help="검색 후보를 리랭커로 다시 정렬 (GPU 권장)",
    )
    ap.add_argument("--rerank-model", default="BAAI/bge-reranker-v2-m3")
    ap.add_argument(
        "--jev-grade",
        action="store_true",
        help="채점 1단계에 Jev (확신 낮으면 LLM). JEV_API_KEY 필요",
    )
    ap.add_argument("--jev-threshold", type=float, default=0.8)
    ap.add_argument(
        "--jev-no-shadow",
        action="store_true",
        help="Jev가 확신하면 LLM 채점을 건너뜀 (기본은 LLM도 같이 돌려 비교 기록)",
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
    s.add_argument("--personas", default="", help="JSON 파일 경로 또는 JSON 글")
    s = sub.add_parser("plan", help="출제 계획표 1단계: 구역 뽑기 + 칸 배정 (LLM 없음)")
    s.add_argument("--docs", required=True)
    s.add_argument("--personas", default="", help="JSON 파일 경로 또는 JSON 글")
    s.add_argument("--mix", default="", help="유형별 칸 수 JSON (기본: 시범 30칸 안)")
    s.add_argument("--seed", type=int, default=42)
    s.add_argument(
        "--n", type=int, default=30, help="문항 수 (mix를 안 주면 문서에 맞춰 나눔)"
    )
    s.add_argument(
        "--personas-by-doc",
        default="",
        help="문서마다 페르소나 JSON 파일 (personas --per-doc 결과 파일)",
    )
    s.add_argument("--out", default="", help="계획표 JSON 저장 경로")
    s = sub.add_parser(
        "author", help="출제 계획표 2단계: 칸마다 질문 만들기 · 검증 → 팀 시험지 형식"
    )
    s.add_argument("--plan", required=True)
    s.add_argument("--docs", required=True)
    s.add_argument("--out-dir", required=True)
    s.add_argument("--max-usd", type=float, default=1.0)
    s = sub.add_parser(
        "author2", help="출제 v1.1: 문서 전문으로 문서마다 몇 문항 + 다시 풀기 검사"
    )
    s.add_argument("--docs", required=True)
    s.add_argument("--out-dir", required=True)
    s.add_argument(
        "--mix", help='유형별 개수 JSON 파일 (기본 {"직접 확인": 4, ...} 30개)'
    )
    s.add_argument("--max-usd", type=float, default=1.0)
    s = sub.add_parser(
        "author3",
        help="출제 v1.3: 지점 찾기 → 주변 확인 → 답 먼저 질문 → 검사 · 강한 모델 다시 풀기 → 고치기 → 최종 처리",
    )
    s.add_argument("--docs", required=True)
    s.add_argument("--out-dir", required=True)
    s.add_argument("--mix", help="유형별 개수 JSON 파일 (기본 30개)")
    s.add_argument("--max-usd", type=float, default=1.5)
    s.add_argument(
        "--recheck-model",
        default=None,
        help="다시 풀기 모델 (기본 runtime.RECHECK_MODEL, 'same'이면 출제와 같은 모델)",
    )
    s = sub.add_parser(
        "graph",
        help="문서 그래프 시제품: 절 → 규정 노드 · 관계(예외 · 대안 · 이어짐 · 참조)",
    )
    s.add_argument("--docs", required=True)
    s.add_argument("--out-dir", required=True)
    s.add_argument("--only", default="", help="문서 id 쉼표로 (예: PUB-D01,PUB-D05)")
    s.add_argument("--max-usd", type=float, default=1.0)
    s = sub.add_parser("personas", help="문서를 보고 페르소나 후보 제안 (LLM 한 번)")
    s.add_argument("--docs", required=True)
    s.add_argument("-n", type=int, default=4)
    s.add_argument("--per-doc", action="store_true", help="문서(파일)마다 따로 후보")
    s.add_argument("--out", default="", help="결과 JSON 저장 경로")
    s = sub.add_parser("regression")
    s.add_argument("--bot", required=True)
    s.add_argument("--docs", required=True)
    s.add_argument("--suite", required=True)
    s.add_argument("--max-usd", type=float, default=1.0)
    s = sub.add_parser("regrade", help="저장된 실행의 봇 답을 지금 채점기로 다시 채점")
    s.add_argument("run_id")
    s.add_argument("--docs", required=True)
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

    reranker = jev_grader = None
    if a.rerank:
        from agentic.rerank import CrossReranker

        reranker = CrossReranker(a.rerank_model, device=a.device)
    if a.jev_grade:
        from agentic.jevgrade import JevGrader

        jev_grader = JevGrader(threshold=a.jev_threshold, shadow=not a.jev_no_shadow)
    rt = Runtime(
        a.runs,
        use_jev=a.jev,
        use_embed=not a.no_embed,
        device=a.device,
        reranker=reranker,
        jev_grader=jev_grader,
    )
    if a.cmd == "mcp":
        return serve(rt)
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
            personas=load_personas(a.personas),
        )
        out = rt.report(rid)
    elif a.cmd == "plan":
        from pathlib import Path

        from agentic.plan import make_plan

        out = make_plan(
            rt.load_docs(a.docs),
            json.loads(a.mix) if a.mix else None,
            load_personas(a.personas),
            a.seed,
            a.n,
            _by_doc(a.personas_by_doc),
        )
        if a.out:
            Path(a.out).write_text(
                json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8"
            )
    elif a.cmd == "author":
        from pathlib import Path

        got = rt.author(load_json(a.plan), a.docs, a.max_usd)
        d = Path(a.out_dir)
        d.mkdir(parents=True, exist_ok=True)

        def lines(name, rows):
            (d / name).write_text(
                "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows),
                encoding="utf-8",
            )

        genre = got["exam"][0]["id"].split("-")[0] if got["exam"] else "Q"
        lines(f"{genre}_시험지{len(got['exam'])}.jsonl", got["exam"])
        lines(f"{genre}_열쇠{len(got['key'])}.jsonl", got["key"])
        lines("results.jsonl", got["results"])
        (d / "summary.json").write_text(
            json.dumps(got["summary"], ensure_ascii=False, indent=1), encoding="utf-8"
        )
        out = got["summary"]
    elif a.cmd in ("author2", "author3"):
        from pathlib import Path

        mix = load_json(a.mix) if a.mix else None
        if a.cmd == "author2":
            got = rt.author2(a.docs, mix, a.max_usd)
        else:
            from agentic.runtime import RECHECK_MODEL

            rm = a.recheck_model or RECHECK_MODEL
            got = rt.author3(a.docs, mix, a.max_usd, None if rm == "same" else rm)
        d = Path(a.out_dir)
        d.mkdir(parents=True, exist_ok=True)

        def rows(name, items):
            (d / name).write_text(
                "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in items),
                encoding="utf-8",
            )

        rows("exam.jsonl", got["exam"])
        rows("key.jsonl", got["key"])
        rows("results.jsonl", got["results"])
        if got.get("review"):
            rows("review.jsonl", got["review"])
        (d / "summary.json").write_text(
            json.dumps(got["summary"], ensure_ascii=False, indent=1), encoding="utf-8"
        )
        out = got["summary"]
    elif a.cmd == "graph":
        from pathlib import Path

        from agentic.docgraph import to_html

        only = [x.strip() for x in a.only.split(",") if x.strip()]
        got = rt.graph(a.docs, only or None, a.max_usd)
        d = Path(a.out_dir)
        d.mkdir(parents=True, exist_ok=True)
        (d / "graph.json").write_text(
            json.dumps(got["graphs"], ensure_ascii=False, indent=1), encoding="utf-8"
        )
        (d / "graph.html").write_text(to_html(got["graphs"]), encoding="utf-8")
        (d / "summary.json").write_text(
            json.dumps(got["summary"], ensure_ascii=False, indent=1), encoding="utf-8"
        )
        out = got["summary"]
    elif a.cmd == "personas":
        out = rt.suggest_personas(a.docs, a.n, per_doc=a.per_doc)
        if a.out:
            from pathlib import Path

            Path(a.out).write_text(
                json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8"
            )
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
    elif a.cmd == "regrade":
        rid = rt.regrade(a.run_id, a.docs, a.max_usd)
        out = {"runId": rid, **rt.compare(a.run_id, rid), "report": rt.report(rid)}
    elif a.cmd == "report":
        out = rt.report(a.run_id)
    elif a.cmd == "explain":
        out = rt.explain(a.run_id, a.qid)
    else:
        out = rt.compare(a.before, a.after)
    print(json.dumps(out, ensure_ascii=False, indent=1))
    if out.get("status") == "failed":
        return 1


if __name__ == "__main__":
    sys.exit(main())
