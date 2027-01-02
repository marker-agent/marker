"""명령줄.

    uv run python -m agentic inspect --docs <PDF 폴더>
    uv run --extra embed python -m agentic explore --bot <봇 설정.json> --docs <PDF 폴더> [--seeds 질문.jsonl] [--personas 사람.json] [--max-questions 20 --max-usd 1.0]
    uv run python -m agentic graph --docs <PDF 폴더> --only PUB-D01,PUB-D05 --out-dir <폴더>   (문서 그래프 시제품)
    uv run python -m agentic personas --docs <PDF 폴더> [-n 4]   (페르소나 후보, 사용자 확인 뒤 --personas로)
    uv run --extra embed python -m agentic regression --bot <봇 설정.json> --docs <PDF 폴더> --suite runs/<run_id>/suite.json
    uv run --extra embed python -m agentic regrade <run_id> --docs <PDF 폴더> [--max-usd 1.0]   (봇 답 그대로, 채점만 다시)
    uv run --extra embed python -m agentic [--jev-grade] cycle --bot <봇 설정.json> --docs <PDF 폴더> --out-dir <폴더>
        [--wiki 위키.json] [--mix 유형별개수.json] [--max-usd 3] [--robust 5,5,3] [--followup-rounds 2] [--explore 3] [--rules 4] [--no-audit] [--no-lint]
        (최종 구조 한 사이클: 위키 → 위키 점검 → 설계서 → 주제별 출제 → 본 시험 → 강건성 → 약한 부분 추가 질문 → 감사 → report.html)
    uv run python -m agentic report <run_id> | explain <run_id> <qid> | compare <이전> <새>
    uv run --extra agent --extra embed python -m agentic [--runs runs] [--jev] [--device cpu | --no-embed] mcp
        [--rerank [--rerank-model 모델]]   검색 후보 리랭크 (GPU 권장)
        [--jev-grade [--jev-threshold 0.8] [--jev-no-shadow [--jev-sample 5]]]   채점 1단계 Jev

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
        help="Jev로도 채점해 기록 (최종 판정은 LLM, --jev-no-shadow면 Jev 맞음을 확정). JEV_API_KEY 필요",
    )
    ap.add_argument("--jev-threshold", type=float, default=0.8)
    ap.add_argument(
        "--jev-trust-wrong",
        action="store_true",
        help="--jev-no-shadow에서 Jev가 확신한 '틀림'도 최종으로 씀 (기본은 '맞음'만. 맞는 답을 확신하며 틀렸다고 한 일이 있음)",
    )
    # 예전 명령이 그대로 돌게 남김 (이제 기본 동작)
    ap.add_argument("--jev-trust-ok-only", action="store_true", help=argparse.SUPPRESS)
    ap.add_argument(
        "--jev-no-shadow",
        action="store_true",
        help="Jev가 확신한 맞음을 최종으로 쓰고 LLM 채점을 건너뜀 (기본은 LLM이 최종, Jev는 기록만)",
    )
    ap.add_argument(
        "--jev-sample",
        type=int,
        default=5,
        help="--jev-no-shadow에서 Jev 확정 답 N개에 1개는 LLM 채점도 해서 주장을 확인 (0 = 안 함)",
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
    s = sub.add_parser(
        "cycle",
        help="최종 구조 한 사이클: 위키 → 설계서 → 출제 → 본 시험 → 강건성 → 탐색 → 감사 → 리포트",
    )
    s.add_argument("--bot", required=True)
    s.add_argument("--docs", required=True)
    s.add_argument("--out-dir", required=True)
    s.add_argument("--wiki", default="", help="만들어 둔 위키 JSON (없으면 새로 만듦)")
    s.add_argument("--mix", help="유형별 개수 JSON 파일 (기본 design.MIX 20개)")
    s.add_argument("--max-usd", type=float, default=3.0)
    s.add_argument("--robust", default="5,5,3", help="바꿔 말하기,반복,멀티턴 개수")
    s.add_argument(
        "--explore",
        type=int,
        default=3,
        help="탐색 에이전트가 정하는 문항 수 (시작 질문은 따로, 0이면 안 함)",
    )
    s.add_argument(
        "--standard",
        default="",
        help="표준약관 JSON (agentic.standard.parse 결과). 주면 표준과 다르게 정한 곳을 출제 힌트로 씀",
    )
    s.add_argument(
        "--no-whole",
        action="store_true",
        help="강한 모델이 문서 전체를 보고 출제하지 않고 위키 주제마다 출제",
    )
    s.add_argument(
        "--small-author",
        action="store_true",
        help="함정 · 주제별 출제 · 말투 바꾸기 · 추가 질문을 강한 모델 대신 기본 모델로 (싸지만 어색할 수 있음)",
    )
    s.add_argument(
        "--rules",
        type=int,
        default=4,
        help="위키 관계(전제 · 한도 · 감액 · 예외)로 만드는 복합 질문 수 (0이면 안 함)",
    )
    s.add_argument("--no-audit", action="store_true")
    s.add_argument("--no-lint", action="store_true", help="위키 점검 건너뛰기")
    s.add_argument(
        "--followup-rounds",
        type=int,
        default=2,
        help="약한 부분 추가 질문 바퀴 수 (0이면 안 함)",
    )
    s.add_argument(
        "--followup-signals", type=int, default=3, help="바퀴마다 약점 신호 최대 수"
    )
    s.add_argument(
        "--recheck-model",
        default=None,
        help="출제 다시 풀기 · 감사 모델 ('same'이면 출제와 같은 모델)",
    )
    sub.add_parser("mcp")
    a = ap.parse_args(argv)

    reranker = jev_grader = None
    if a.rerank:
        from agentic.rerank import CrossReranker

        reranker = CrossReranker(a.rerank_model, device=a.device)
    if a.jev_grade:
        from agentic.jevgrade import JevGrader

        jev_grader = JevGrader(
            threshold=a.jev_threshold,
            shadow=not a.jev_no_shadow,
            trust_wrong=a.jev_trust_wrong,
            sample=a.jev_sample,
        )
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
    elif a.cmd == "cycle":
        from agentic.runtime import RECHECK_MODEL

        rm = a.recheck_model or RECHECK_MODEL
        got = rt.cycle(
            load_json(a.bot),
            a.docs,
            a.out_dir,
            wiki_path=a.wiki or None,
            mix=load_json(a.mix) if a.mix else None,
            max_usd=a.max_usd,
            robust_n=tuple(int(x) for x in a.robust.split(",")),
            explore_n=a.explore,
            rule_n=a.rules,
            whole_on=not a.no_whole,
            strong_author=not a.small_author,
            standard_path=a.standard or None,
            audit_on=not a.no_audit,
            lint_on=not a.no_lint,
            followup_rounds=a.followup_rounds,
            followup_signals=a.followup_signals,
            focus_on=not a.no_focus,
            recheck_model=None if rm == "same" else rm,
            log=lambda x: print(x, file=sys.stderr, flush=True),
        )
        met = got["metrics"]
        out = {
            k: met[k]
            for k in (
                "progress",
                "counts",
                "accuracy",
                "groundedness",
                "byType",
                "errorCodes",
                "cost",
                "runs",
            )
        }
        out["report"] = got["out"] + "/report.html"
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
