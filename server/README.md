# server

MARKER API 서버예요. FastAPI이고, DB는 psycopg로 SQL을 직접 써요 (ORM 없음).

| 파일 | 하는 일 |
| --- | --- |
| `main.py` | 앱 만들기, `/api` 라우터 붙이기, 시작 · 종료 때 DB 연결 풀 열고 닫기 |
| `config.py` | 레포 맨 위 `.env`에서 설정 읽기 |
| `db.py` | DB 연결 풀 (`get_pool`로 꺼냄) |
| `worker.py` | Celery 앱 (작업 큐). broker · backend 모두 Redis (`REDIS_URL`) |
| `tasks.py` | Celery 작업. 지금은 연결 확인용 가짜 작업 `ping`만 있음 |
| `routes/health.py` | `GET /health`: DB에 `SELECT 1` |
| `routes/tasks.py` | 작업 큐 연결 확인용 **임시** 주소 (`/api/tasks/...`) |
| `sql/` | 표를 만들고 바꾸는 SQL (번호 순서대로, 001~). 설명은 [docs/db.md](../docs/db.md) |
| `tests/` | 서버 테스트 (가짜 DB로 돌아요) |

## 서버 실행 (레포 맨 위에서)

1. `uv sync` (처음 한 번)
2. 레포 맨 위 `.env`에 `DATABASE_URL` 넣기 (아래 "준비")
3. `uv run uvicorn server.main:app --reload`
4. 브라우저로 확인
   - http://127.0.0.1:8000/health → `{"status": "ok", "db": "ok"}`. DB에 못 붙으면 `503`과 `{"status": "error", "db": "down"}`
   - http://127.0.0.1:8000/docs → API 목록

테스트: `uv run pytest server/tests -q` (실제 DB · Redis 없이 돌아요)

## 작업 큐 (Celery + Redis)

오래 걸리는 일(평가 실행 등)은 서버가 직접 하지 않고 작업 큐에 넘겨요. 작업자(worker)가 Redis에서 일을 꺼내 처리해요.
지금은 **연결 확인용 가짜 작업 `ping`만** 있어요. 평가 실행 · DB 저장 같은 진짜 작업은 다음 단계예요.

준비: Redis 켜기 (`docker compose up -d`), 레포 맨 위 `.env`에 `REDIS_URL` (없으면 `redis://localhost:26379/0`을 써요)

터미널 두 개를 열어요 (둘 다 레포 맨 위에서).

| 터미널 | 명령 | 하는 일 |
| --- | --- | --- |
| 1 | `uv run uvicorn server.main:app --reload` | API 서버 |
| 2 | `uv run celery -A server.worker worker --pool=solo --loglevel=info` | 작업자 |

- **윈도는 `--pool=solo`가 꼭 필요해요.** Celery 기본 풀은 윈도에서 작업을 받기만 하고 처리하지 못해요.
- 작업 코드(`server/tasks.py`)를 고치면 작업자를 껐다 켜야 해요 (`--reload`는 API 서버에만 걸려요).

확인: http://127.0.0.1:8000/docs 에서

1. `POST /api/tasks/ping` (seconds=3) → `202` `{"taskId": "..."}`
2. `GET /api/tasks/{taskId}` → `status`가 `PENDING` → `STARTED` → 3초 뒤 `SUCCESS`, `result`는 `{"pong": true, "slept": 3}`

| 주소 | 답 |
| --- | --- |
| `POST /api/tasks/ping?seconds=3` | 작업을 넘기고 바로 `202` `{"taskId"}`. seconds는 0~60. Redis가 꺼져 있으면 `503` |
| `GET /api/tasks/{taskId}` | `{"taskId", "status", "result"}`. status는 `PENDING` · `STARTED` · `SUCCESS` · `FAILURE`. 모르는 taskId도 `PENDING`이에요 |

이 두 주소는 **연결 확인용 임시**예요. 진짜 작업이 생기면 바꾸거나 지워요 ([docs/api.md](../docs/api.md)에는 아직 안 올렸어요).

## DB에 데이터 넣기

### 준비

레포 맨 위 `.env`에 DB 접속 주소를 넣어요. 접속 정보는 DB 담당에게 카카오톡 1:1로 받아요 (Slack은 DM도 안 돼요).

```
DATABASE_URL=postgresql://<계정>:<비밀번호>@<서버 주소>:25432/marker?connect_timeout=10
```

### 실행 순서 (레포 맨 위에서)

| 순서 | 명령                                                                                                                        | 하는 일                                     |
| ---- | --------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------- |
| 1    | `uv run python server/db_check.py`                                                                                          | DB에 붙는지 확인 (접속 계정 · DB 버전 출력) |
| 2    | `uv run python server/load_answers.py data/m0/answers-tune.jsonl`                                                           | 답 파일 → 질문 · 실행 · 답 · 봇 근거        |
| 3    | `cd agent && uv run python -m judge.run_m0 --answers ../data/m0/answers-tune.jsonl --out ../data/m0/m0-tune.jsonl && cd ..` | m0로 채점해서 판정 파일 만들기              |
| 4    | `uv run python server/load_verdicts.py data/m0/m0-tune.jsonl`                                                               | 판정 파일 → 채점실행 · 판정                 |

- 2번은 다시 돌려도 겹쳐 들어가지 않아요.
- 4번은 돌릴 때마다 채점실행(`judge_run`)이 새로 생겨요. 같은 답을 다시 채점한 기록이에요.
- 표 구조는 [docs/db.md](../docs/db.md)를 보세요.
