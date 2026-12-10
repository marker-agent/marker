# server

기술 스택이 정해지면 여기에 시작 방법을 적습니다. 파이썬 환경은 레포 맨 위에서 `uv sync` 한 번이면 돼요 ([setup.md](../docs/setup.md)).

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
