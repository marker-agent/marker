# 전체 구조 (architecture.md)

화면 · 서버 · 채점 엔진 · DB가 어떻게 이어지고, 어디까지가 누구 일인지 한 장으로 정리한 문서예요. 이미 정한 것만 적었어요. 자세한 약속은 각 문서를 보세요: API는 [api.md](api.md), 표는 [db.md](db.md), JSON 모양은 [data-format.md](data-format.md), 채점은 [judging.md](judging.md).

## 1. 쓰는 방법 2가지, 엔진은 하나

| | 일반 사용자 | 개발자 |
| --- | --- | --- |
| 쓰는 곳 | 웹사이트 (우리 서버) | 자기 PC · GitHub (우리 서버 없이) |
| 채점 엔진 | `agent/` | 같은 `agent/` |
| 결과 저장 | PostgreSQL (AWS) | 자기 PC의 파일 |
| LLM 비용 | 우리 (한 달 3번 무료) | 자기 API 키 |

### 웹으로 쓸 때

```mermaid
flowchart LR
    U[사용자] --> F["화면<br/>frontend/ (Next.js)"]
    F -- "/api · /ws" --> S["서버<br/>server/ (FastAPI)"]
    S -- 일 맡기기 --> Q[("작업 큐<br/>Redis")]
    Q --> W[작업자]
    W -- 부름 --> A["채점 엔진<br/>agent/"]
    A -- 질문 --> B["평가할 챗봇<br/>(남이 만든 것)"]
    A -- 채점 요청 --> L[LLM · Jev]
    W -- 답 · 판정 저장 --> D[("PostgreSQL<br/>+ pgvector")]
    S -- 읽고 쓰기 --> D
```

### 개발자가 쓸 때

```mermaid
flowchart LR
    C["명령 하나<br/>pipeline.run"] --> A["채점 엔진<br/>agent/"]
    A -- 질문 --> B[평가할 챗봇]
    A -- "채점 요청 (자기 키, LLM 채점일 때)" --> L[LLM]
    A --> R["파일로 저장<br/>답 · 판정 · 리포트"]
```

## 2. 평가 한 번이 도는 순서 (웹)

1. 화면에서 봇 · 문서 · 시험지를 고르고 시작하면 서버가 `run`과 `judge_run`을 만들고, 바로 `202`로 답해요.
2. 오래 걸리는 일은 작업 큐로 가고, 작업자가 채점 엔진을 불러요.
3. 엔진이 봇에게 묻고 답을 받아요. 답은 한 번 받아 얼려 둬요 (`run` · `turn`).
4. 얼린 답을 채점해요 (`judge_run` · `verdict`). 채점기를 바꿔도 봇에게 다시 묻지 않아요.
5. 화면은 `GET /api/runs/{runId}`를 몇 초마다 다시 불러 진행을 보고, 끝나면 리포트를 열어요. 합계와 비율은 그때 계산해요. 실시간 WebSocket은 m6 뒤에 붙여요 (12/17, [api.md](api.md)).

## 3. 부품마다 하는 일

| 부품 | 하는 일 | 하지 않는 일 | 담당 |
| --- | --- | --- | --- |
| `frontend/` | 보여 주기, API 부르기 | DB · 봇 · LLM을 직접 부르기, 채점 | 조영동 |
| `server/` | API · 로그인 · 작업 큐 · 저장 · 횟수 제한 | 채점 규칙 갖기 (엔진을 불러서 씀) | 유능한 |
| `agent/connect` | 챗봇에게 묻고 답을 약속한 모양으로 바꾸기 | 채점 | 김하윤 |
| `agent/judge` | 답 채점 (규칙 · LLM, 나중에 Jev) | 봇 부르기, DB 저장 | 김하윤 |
| `agent/pipeline` | 묻기 → 채점 → 리포트를 잇기 | 채점 규칙 갖기 | 김하윤 |
| DB | 질문 · 답 · 판정 · 문서 조각 저장 | 합계 · 비율 저장 | 유능한 |
| [marker-bots](https://github.com/marker-agent/marker-bots) | 평가받는 챗봇 | MARKER 코드와 섞이기 | 장건웅 · 유능한 · 문건후 |

## 4. 넘지 않는 선

- **`agent/`는 `server/`와 DB를 몰라야 해요.** 그래야 개발자가 우리 서버 없이 쓸 수 있어요. 저장은 부른 쪽(서버 · 작업자 · 명령)이 해요.
- **화면은 서버 API만 불러요.** 점수도 화면에서 다시 계산하지 않아요.
- **MARKER는 챗봇의 DB를 읽지 않아요.** 답은 봇의 API로, 문서는 올리기 · URL · 봇의 `/documents`로만 받아요. 그래야 아무 챗봇이나 채점할 수 있어요.
- **부품 사이에는 [data-format.md](data-format.md)의 JSON만 오가요.** 칸 이름은 camelCase이고, DB의 snake_case는 서버가 바꿔요.
- **비밀값은 `.env`에만 둬요.** 봇 설정에는 `${이름}`만 적어요.

## 5. 지금 있는 것 (12/11)

| 있음 | 아직 없음 |
| --- | --- |
| 봇 연결, 규칙 채점(m0.3), LLM 채점(m1), 한 줄 흐름(지금은 m0로 채점), DB 표(001~006), DB에 답 · 판정 넣는 스크립트 | FastAPI 서버, 작업자, 화면, 문서 읽기 · 근거 검색, 질문 만들기, 되묻기 · 꼬리질문, Jev |

## 6. 아직 정할 것

- 작업 큐: Redis + RQ예요 (12/18 Celery에서 바꿈, 영동 제안). 엔진 · DB 연결이 동기 함수라 RQ 작업으로 그대로 넣어요. RQ 작업자는 윈도에서 안 돌아서 도커(`docker compose up worker`)로 띄워요. 평가 실행 · 저장은 `server/README.md` (유능한)
- [통합 에이전트 실험본](../agent/agentic/README.md)의 CLI와 MCP에서 LangGraph로 탐색과 회귀를 실행합니다. 웹 서버의 평가 작업자는 기존 경로를 사용합니다.
- 개발자용 `.marker.yml` 모양 (`marker init` · `marker run`을 만들 때 정함)

`marker ui` 화면은 정했어요 (12/17, #220): 서버 없이 판정 파일(`verdicts.jsonl`)을 읽어 그리고, 키 값은 안 보이고(있음/없음만), 부분은 틀림 쪽으로 세고, `127.0.0.1`에서만 띄워요. 판정 JSON 모양([data-format.md](data-format.md))이 개발자와의 약속이에요.
