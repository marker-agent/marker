"""`marker` 명령 (#233): 개발자 모드에서 긴 `python -m …` 대신 쓴다.

    marker run --bot connect/bots/v1.json --questions q.jsonl [--judge m0|m1|m2] [--limit 3]
    marker ui                      # data/runs/의 결과 폴더 전부, 최신 순
    marker ui <결과 폴더> [...]     # 첫 폴더가 지금 검사, 나머지는 검사 목록에
    marker demo                    # 연습봇 · 연습 질문 (키 없이 따라 해 보기)

부품(pipeline · judge · ui …)은 import 이름을 바꾸지 않고, 부품 폴더를 경로에 넣어서 부른다
(server/engine.py와 같은 방식). 부품 폴더는 두 곳 중 하나다.
- 레포에서 `uv sync`: 옆 폴더 agent/ (편집 가능 설치)
- `uv tool install` 등 설치본: agent/ 전체가 marker_agent/ 상자 하나로 들어 있다 (pyproject force-include).
  흔한 이름(ui · judge …)이 남의 파이썬 맨 바깥에 깔리지 않게 상자에 넣었다
설치본에서는 결과 폴더(data/runs/) · .env · 봇 설정(bots/) · 질문 파일 경로를 지금 폴더 기준으로 쓴다
(설치 폴더에 쓰지 않게). 이 판단은 places() 한 곳에서 하고 화면(ui)도 그걸 부른다.
"""

from __future__ import annotations

import sys
from dataclasses import dataclass
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]


def find_agent_dir(here: Path = HERE) -> tuple[Path, bool]:
    """(부품 폴더, 레포인가). 레포면 marker_cli 옆이 agent/ 자신, 설치본이면 옆의 marker_agent/."""
    if (here / "pipeline").is_dir():
        return here, True
    box = here / "marker_agent"
    if (box / "pipeline").is_dir():
        return box, False
    raise SystemExit(
        f"MARKER 부품을 못 찾았어요: {here} 옆에 agent/ 또는 marker_agent/가 없어요"
    )


AGENT_DIR, IN_REPO = find_agent_dir()
BOTS_FOLDER = "bots"  # 설치본에서 내 봇 설정을 두는 폴더 (지금 폴더 아래)


@dataclass(frozen=True)
class Places:
    """레포인가 설치본인가에 따라 바뀌는 자리를 한 곳에서 정한다 (#241). 화면(ui)도 이것만 부른다.

    base는 상대 경로(질문 파일 등) · .env · data/runs의 기준 폴더: 레포면 레포 맨 위, 설치본이면 지금 폴더.
    """

    in_repo: bool
    agent_dir: Path
    base: Path
    bot_dirs: tuple[tuple[Path, bool], ...]  # (폴더, 예시인가). 앞쪽이 먼저 보임
    command: str  # 화면에 보일 명령 앞부분

    @property
    def env_file(self) -> Path:
        return self.base / ".env"

    @property
    def runs_dir(self) -> Path:
        return self.base / "data" / "runs"


def places(
    cwd: Path | None = None, agent_dir: Path = AGENT_DIR, in_repo: bool = IN_REPO
) -> Places:
    examples = agent_dir / "connect" / "bots"
    if in_repo:
        base = agent_dir.parent
        dirs = ((examples, False), (base / BOTS_FOLDER, False))  # 뒤는 marker demo용
        return Places(True, agent_dir, base, dirs, "uv run marker")
    base = Path.cwd() if cwd is None else cwd
    return Places(
        False,
        agent_dir,
        base,
        ((base / BOTS_FOLDER, False), (examples, True)),
        "marker",
    )


USAGE = """사용법:
  marker run --bot <봇.json> --questions <질문.jsonl> [--judge m0|m1|m2]   봇에 질문 → 채점 → 리포트
  marker ui [결과 폴더 ...]                                               결과를 창으로 보기
  marker demo                                                             연습 파일을 만들고 연습봇 켜기 (키 필요 없음)"""


def _agent_path() -> None:
    if str(AGENT_DIR) not in sys.path:
        sys.path.insert(0, str(AGENT_DIR))
    if not IN_REPO:  # 설치본: 결과 · .env를 설치 폴더가 아니라 지금 폴더 기준으로
        import pipeline.run

        here = places()
        pipeline.run.RUNS_DIR = here.runs_dir
        pipeline.run.REPO_ENV = here.env_file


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

        if rest and not rest[0].startswith("-") and not Path(rest[0]).exists():
            print(f"결과 폴더가 없어요: {rest[0]}", file=sys.stderr)
            return 1
        return ui_main(ui_args(rest, RUNS_DIR))  # 결과가 없으면 빈 화면으로 연다
    if cmd == "demo":
        from marker_cli.demo import main as demo_main

        here = places()
        return demo_main(here.base, here.command)
    print(f"모르는 명령이에요: {cmd}\n{USAGE}", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
