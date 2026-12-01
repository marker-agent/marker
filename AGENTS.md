# AGENTS.md

이 레포에서 일하는 AI 코딩 도구(Claude Code, Codex, Cursor, Copilot 등)를 위한 안내입니다.
사람용 문서는 [README.md](README.md)와 [CONTRIBUTING.md](CONTRIBUTING.md)이고, 이 파일은 그 내용을 AI가 지켜야 할 규칙으로 정리한 것입니다.

## 프로젝트

**MARKER**: 챗봇 검증 에이전트. 남이 만든 챗봇에게 질문을 던지고, 답이 문서와 맞는지 근거를 들어 채점하고, 틀린 답에 형광펜을 칠해 줍니다.

흐름: 봇 연결 → 문서 읽기 → 질문 생성 → 대화·되묻기 → 채점 (Jev → 애매하면 LLM) → 리포트

| 폴더 | 내용 |
| --- | --- |
| `frontend/` | 화면 (React) |
| `server/` | API 서버 |
| `agent/` | 평가 엔진 (LangGraph: 질문 생성 · 대화 · 근거 검색 · 판정) |
| `docs/` | 설계 · 부품 사이 약속(데이터 형식) |

기술 스택은 아직 다 정해지지 않았습니다. 정해지지 않은 라이브러리·프레임워크를 임의로 들여오지 말고 먼저 물어보세요.

**작업 전에 [docs/team-context.md](docs/team-context.md)를 읽으세요.** 팀이 정한 것(시험 대상 문서, 역할, 일정, 평가 규칙)과 아직 정하지 않은 것(서버 구조 등)이 정리되어 있습니다. 결정이 바뀌는 작업을 하면 그 문서도 같은 PR에서 고칩니다.

## 팀 맥락

- 역할 · 일정 · 결정 사항 같은 팀 맥락은 [docs/team-context.md](docs/team-context.md)에 둡니다. 파일이 있으면 작업 전에 읽습니다.
- 이 파일과 `docs/team-context.md`에는 팀 모두에게 필요한 것만 넣습니다. 개인 취향(답하는 말투, 이미지 도구 등)은 각자 PC의 전역 지침에 둡니다.

## 개발 환경

- DB(PostgreSQL + pgvector), Redis, Adminer는 도커로 띄웁니다: `docker compose up -d` (자세한 건 `docs/setup.md`)
- 설정은 `.env`에서 읽습니다. 없으면 `.env.example`을 복사해서 만듭니다.
- 윈도 포트 충돌 때문에 바깥 포트는 DB `25432`, Redis `26379`, Adminer `8081`입니다.

## 부품 사이 약속

- 질문 · 답 · 판정의 JSON 형식은 [docs/data-format.md](docs/data-format.md)가 기준입니다.
- 형식을 바꾸는 코드를 쓰면 같은 PR에서 `docs/data-format.md`도 고칩니다. 형식 변경은 팀 합의가 필요하니 PR 설명에 분명히 적습니다.

## 이슈

- 작업은 이슈에서 시작합니다. 이슈 번호 없이 작업을 시작하지 않습니다. 없으면 먼저 `.github/ISSUE_TEMPLATE/` 양식으로 이슈를 만듭니다.
- 라벨은 영역 1개(`① 봇 연결` `② 문서·근거` `③ 질문·대화` `④ 채점·리포트` `⑤ 비교·운영` `화면`)와 종류 1개(`기능` `버그` `문서`)를 붙입니다.
- PR 본문에 `Closes #번호`를 적어, 합쳐지면 이슈가 자동으로 닫히게 합니다.

## Git 규칙

- 기본 브랜치는 `dev`입니다. `main`, `dev`에는 직접 push하지 않고 항상 PR로 합칩니다.
- 작업은 최신 `dev`에서 브랜치를 만들어 시작합니다. 이름은 영어 소문자와 `-`만: `feat/…` `fix/…` `docs/…` `chore/…`
- 커밋 메시지: `종류: 무엇을 했는지` (한국어 OK). 종류는 `feat` `fix` `docs` `refactor` `test` `chore`. 한 커밋에 한 가지 일만.
- PR은 `dev`로 보내고, `.github/pull_request_template.md` 양식을 채웁니다. 합칠 때는 Squash and merge. 작게 자주 올립니다.
- **커밋 메시지와 PR 본문에 AI 도구 서명을 넣지 않습니다.** `Co-Authored-By: Claude …`, `🤖 Generated with …` 같은 줄은 빼세요.

## 비밀값

- API 키는 `.env`에만 넣습니다. `.env`는 절대 커밋하지 않습니다.
- 새 키가 필요하면 `.env.example`에 **값 없이** 이름만 추가합니다.
- 코드·로그·문서·PR에 실제 키를 적지 않습니다.
