# server

MARKER API 서버예요. FastAPI이고, DB는 psycopg로 SQL을 직접 써요 (ORM 없음).

| 파일 | 하는 일 |
| --- | --- |
| `main.py` | 앱 만들기, `/api` 라우터 붙이기, 시작 · 종료 때 DB 연결 풀 열고 닫기 |
| `config.py` | 레포 맨 위 `.env`에서 설정 읽기 |
| `db.py` | DB 연결 풀 (`get_pool`로 꺼냄) |
| `routes/health.py` | `GET /health`: DB에 `SELECT 1` |
| `sql/` | 표를 만들고 바꾸는 SQL (번호 순서대로, 001~). 설명은 [docs/db.md](../docs/db.md) |
| `tests/` | 서버 테스트 (가짜 DB로 돌아요) |

## 서버 실행 (레포 맨 위에서)

1. `uv sync` (처음 한 번)
2. 레포 맨 위 `.env`에 `DATABASE_URL` 넣기 (아래 "준비")
3. `uv run uvicorn server.main:app --reload`
4. 브라우저로 확인
   - http://127.0.0.1:8000/health → `{"status": "ok", "db": "ok"}`. DB에 못 붙으면 `503`과 `{"status": "error", "db": "down"}`
   - http://127.0.0.1:8000/docs → API 목록

테스트: `uv run pytest server/tests -q` (실제 DB 없이 돌아요)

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
