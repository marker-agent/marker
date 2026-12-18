"""`marker` 명령 (#233): 개발자 모드에서 긴 `python -m …` 대신 쓴다.

    marker run --bot connect/bots/v1.json --questions q.jsonl [--judge m0|m1|m2] [--limit 3]
    marker ui                      # data/runs/의 결과 폴더 전부, 최신 순
    marker ui <결과 폴더> [...]     # 첫 폴더가 지금 검사, 나머지는 검사 목록에

설치되는 건 이 부품 하나뿐이다. 나머지(pipeline · judge · ui …)는 server/engine.py처럼
agent/ 폴더를 경로에 넣어서 부른다 (패키지 이름을 바꾸지 않으려고).
"""

from __future__ import annotations

import sys
from pathlib import Path

AGENT_DIR = Path(__file__).resolve().parents[1]
USAGE = """사용법:
  marker run --bot <봇.json> --questions <질문.jsonl> [--judge m0|m1|m2]   봇에 질문 → 채점 → 리포트
  marker ui [결과 폴더 ...]                                               결과를 창으로 보기"""


def _agent_path() -> None:
    if str(AGENT_DIR) not in sys.path:
        sys.path.insert(0, str(AGENT_DIR))


def find_runs(root: Path) -> list[Path]:
    """root 아래에서 판정 파일이 있는 결과 폴더를 최신 순으로."""
    if not root.is_dir():
        return []
    runs = [d for d in root.iterdir() if (d / "verdicts.jsonl").is_file()]
    return sorted(
        runs, key=lambda d: (d / "verdicts.jsonl").stat().st_mtime, reverse=True
    )


def ui_args(argv: list[str], runs_dir: Path) -> list[str]:
    """`marker ui`의 인자를 ui.dashboard 인자로 바꾼다.

    폴더를 주면 그 안의 verdicts.jsonl · answers.jsonl로 바꾸고, 파일이나 --옵션은 그대로 넘긴다.
    판정 파일을 하나도 안 주면 runs_dir의 결과 폴더 전부.
    """
    files, answers, rest = [], [], []
    for x in argv:
        p = Path(x)
        if not x.startswith("-") and p.is_dir():
            files.append(p / "verdicts.jsonl")
            if (p / "answers.jsonl").is_file():
                answers.append(p / "answers.jsonl")
        elif not x.startswith("-") and p.suffix == ".jsonl" and not rest:
            files.append(p)
        else:
            rest.append(x)
    if not files:
        for d in find_runs(runs_dir):
            files.append(d / "verdicts.jsonl")
            if (d / "answers.jsonl").is_file():
                answers.append(d / "answers.jsonl")
    if answers and "--answers" not in rest:
        rest = ["--answers", *map(str, answers), *rest]
    return [*map(str, files), *rest]


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    _agent_path()
    if not argv or argv[0] in ("-h", "--help"):
        print(USAGE)
        return 0
    cmd, rest = argv[0], argv[1:]
    if cmd == "run":
        from pipeline.run import main as run_main

        return run_main(rest)
    if cmd == "ui":
        from pipeline.run import RUNS_DIR
        from ui.dashboard import main as ui_main

        args = ui_args(rest, RUNS_DIR)
        if not args or args[0].startswith("-"):
            print(
                f"결과 폴더가 없어요. 먼저 marker run으로 검사를 돌리거나 폴더를 주세요 ({RUNS_DIR})",
                file=sys.stderr,
            )
            return 1
        return ui_main(args)
    print(f"모르는 명령이에요: {cmd}\n{USAGE}", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
