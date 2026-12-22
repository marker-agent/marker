# AGENTS.md

이 레포에서 일하는 AI 코딩 도구를 위한 규칙입니다. 사람용 문서는 [README.md](README.md)와 [CONTRIBUTING.md](CONTRIBUTING.md)입니다.
이 파일과 `docs/team-context.md`에는 모두에게 필요한 **지금 규칙만 짧게** 적습니다. 이유 · 옛 기록은 표의 다른 문서에, 개인 취향은 각자 PC의 전역 지침에 둡니다.

## 프로젝트

**MARKER**: 챗봇 검증 에이전트. 챗봇에게 질문을 던지고, 답이 문서와 맞는지 근거를 들어 채점하고, 틀린 답에 형광펜을 칠합니다.

흐름: 봇 연결 → 문서 읽기 → 질문 생성 → 대화·되묻기 → 채점 (Jev → 애매하면 LLM) → 리포트

폴더: `frontend/` 화면(Next.js) · `server/` API · `agent/` 평가 엔진 · `docs/` 설계와 약속

## 일에 맞는 문서만 읽기

| 할 일 | 먼저 읽을 것 |
| --- | --- |
| 팀이 정한 것 · 폴더 담당 | [docs/team-context.md](docs/team-context.md) (짧은 요약, 자세한 문서는 거기서 고르기) |
| 채점 코드 · 프롬프트 | [docs/jev.md](docs/jev.md), [docs/evaluation.md](docs/evaluation.md) |
| 질문 · 답 · 판정 JSON | [docs/data-format.md](docs/data-format.md) (기준 문서) |
| 화면 | [frontend/AGENTS.md](frontend/AGENTS.md) |
| 설치 · 포트 · LangSmith | [docs/setup.md](docs/setup.md) |
| PR 올리기 · 리뷰어 · Slack 글 | [CONTRIBUTING.md](CONTRIBUTING.md) |
| 리뷰 | **`dev` 브랜치의** [REVIEW.md](REVIEW.md) |

## 명령

- 환경: `docker compose up -d`, `uv sync`. 실행은 `uv run …`, 패키지는 `uv add`로만 (`pip install` 금지).
- 커밋 전: `uv run ruff check --fix .` · `uv run ruff format .` (맨 위 폴더), `uv run pytest -q` (`agent/`).

## 먼저 물어보기

- 정해지지 않은 라이브러리 · 프레임워크를 임의로 들여오지 않습니다.
- 데이터 형식 · DB · API 모양 · 공용 설정 · 의존성 · 팀 규칙 문서 · 채점 기준을 바꾸거나 남의 폴더 · 코드를 고치면, 관련된 사람을 리뷰어로 지정하고 그 사람이 승인해야 합칩니다.
- 형식이나 팀 결정이 바뀌면 `docs/data-format.md` · `docs/team-context.md`도 같은 PR에서 고칩니다.

## Git

- 이슈 번호 없이 시작하지 않습니다. 없으면 이슈부터 만들고, 영역 라벨 1개와 종류 라벨 1개를 붙입니다. PR 본문에 `Closes #번호`를 적습니다.
- 최신 `dev`에서 `feat/…` `fix/…` `docs/…` `chore/…` 브랜치를 만들어 `dev`로 PR을 보냅니다. `main` · `dev`에 직접 push하지 않습니다.
- 커밋은 `종류: 무엇을 했는지`, 한 커밋에 한 가지 일만. PR은 템플릿을 채우고 작게 올립니다.
- AI는 승인하지 않습니다. `--admin`은 사용자가 직접 요청할 때만 씁니다.
- 커밋과 PR 본문에 AI 도구 서명을 넣지 않습니다.
- PR을 만들면 Slack 공유 글(3줄)을 써 줍니다. 모양은 CONTRIBUTING, 올리는 건 사람이 합니다.

## 다 됐다의 기준

- 코드를 고치면 샘플 질문 3개로 봇 호출 → 채점 → 리포트까지 실제로 돌리고, 명령 · 출력 · 바뀐 점수를 PR에 붙입니다.
- 새 기능은 E2E 테스트 먼저. 단위 테스트에서는 LLM을 실제로 부르지 않습니다.
- 들쑥날쑥한 테스트는 sleep · 건너뛰기 · 재실행으로 넘기지 말고 원인을 찾습니다. 못 찾으면 지우고 이유를 남깁니다.
- 3번 고쳐도 실패하면 멈추고, 무엇이 실패했고 무엇을 해 봤는지 알립니다.
- 채점 점수 · 비식별화처럼 절대 깨지면 안 되는 조건은 [docs/evaluation.md](docs/evaluation.md) "테스트로 지킬 조건"을 따릅니다.
- 같은 실수가 두 번 나오면 이 파일이나 `REVIEW.md`에 규칙을 넣자고 제안합니다.

## 채점 기준은 건드리지 않는다

- 루브릭 · 정답지 · 사람 라벨은 기능 작업 중에 고치지 않습니다. 바꿀 때는 별도 PR로 올리고 사람이 승인합니다.
- 튜닝 중에는 시험용 평가셋을 열지 않습니다. 봉인 시험지는 LangSmith 등 밖으로 절대 올리지 않습니다.
- 채점 로직 · 프롬프트를 바꾸면 같은 평가셋으로 이전 버전과 비교해, 달라진 문항과 사람 라벨 기준 재현율 · 정밀도를 PR에 적습니다.

## 비밀값 · 개인정보

- 키는 `.env`에만 넣고 커밋하지 않습니다. 새 키는 `.env.example`에 이름만 추가합니다.
- 키를 코드 · 로그 · 문서 · PR · Slack(DM 포함)에 적지 않습니다. 올렸다면 지우고 팀에 알린 뒤 재발급합니다.
- 테스트 데이터는 지어낸 것만 씁니다. 실제 개인정보를 넣지 않습니다.
