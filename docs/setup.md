# 개발 환경 한 번에 세팅하기 (Docker)

MARKER에 필요한 DB·작업 큐는 **도커로 한 번에** 띄웁니다. 각자 PC에 PostgreSQL이나 Redis를 따로 설치하지 않아요.

## 준비물

- **Git**
- **Docker Desktop** (윈도·맥) — 설치 후 실행해 두기. 윈도는 설치할 때 WSL 2 사용을 켜 주세요.

## 처음 한 번

```bash
git clone https://github.com/marker-agent/marker.git
cd marker
cp .env.example .env          # 윈도 PowerShell: Copy-Item .env.example .env
docker compose up -d
```

## 잘 떴는지 확인

```bash
docker compose ps
```

`marker-db`, `marker-redis`, `marker-adminer`가 모두 `running (healthy)`면 성공이에요.

| 무엇 | 주소 | 계정 |
| --- | --- | --- |
| DB (PostgreSQL + pgvector) | `localhost:25432` | `.env`의 POSTGRES_USER / POSTGRES_PASSWORD |
| Redis (작업 큐) | `localhost:26379` | 없음 |
| Adminer (DB 표 보는 화면) | http://localhost:8081 | 시스템 PostgreSQL · 서버 `db` · 위 계정 |

## 매일 쓰는 명령

| 하고 싶은 것 | 명령 |
| --- | --- |
| 켜기 | `docker compose up -d` |
| 끄기 (데이터는 남음) | `docker compose down` |
| 로그 보기 | `docker compose logs -f db` |
| **DB를 처음 상태로 초기화** (데이터 삭제) | `docker compose down -v` 후 `docker compose up -d` |

## 자주 막히는 것

- **포트가 이미 쓰이고 있다고 나와요** → `.env`에서 `DB_PORT`, `REDIS_PORT`, `ADMINER_PORT`를 다른 숫자로 바꾸고 다시 `up`. 윈도는 재부팅 뒤 5432 근처 포트를 예약해서 막을 때가 있어 기본값을 25432로 두었어요.
- **`docker` 명령이 없다고 나와요** → Docker Desktop이 켜져 있는지 확인하세요.
- **`.env`를 바꿨는데 DB 계정이 그대로예요** → DB는 처음 만들 때만 계정을 읽어요. `docker compose down -v`로 초기화하세요.

## 파이썬 환경 (uv)

파이썬 패키지는 **uv**로 모두 같은 버전을 씁니다. 파이썬도 3.11로 고정돼 있어서, PC에 다른 버전이 깔려 있어도 괜찮아요.

처음 한 번 uv 설치:

```powershell
# 윈도 PowerShell
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
```

```bash
# 맥
curl -LsSf https://astral.sh/uv/install.sh | sh
```

설치 후 터미널을 새로 열고, 레포 폴더에서:

| 하고 싶은 것 | 명령 |
| --- | --- |
| 환경 맞추기 (처음 · pull 받은 뒤) | `uv sync` |
| 테스트 | `cd agent` 후 `uv run pytest -q` |
| 파이썬 파일 실행 | `uv run python 파일.py` |
| 패키지 추가 | `uv add 패키지이름` → `pyproject.toml`·`uv.lock`이 바뀜, 둘 다 커밋 |

- 환경을 따로 켤(activate) 필요 없어요. `uv run`이 알아서 `.venv`를 써요.
- `pip install`은 쓰지 마세요. 내 PC에만 깔려서 팀원과 버전이 달라져요.
- VS Code에서는 파이썬 인터프리터로 레포의 `.venv`를 고르면 돼요.

## LangSmith (디버깅용 추적)

- 추적(trace)만 씁니다 (12/7). **기본은 꺼 둠**, `--run`을 붙였을 때만 보냅니다.
- 올리는 건 튜닝용만, **봉인 시험지는 절대 올리지 않습니다.**
- 기준은 우리 코드입니다. CI는 LangSmith 없이 돌아야 합니다.
- 넣을 때는 `uv add langsmith` PR(먼저 말하는 일), 키는 `.env.example`에 `LANGSMITH_API_KEY` 이름만 적습니다.

## 앞으로

API 서버 · 작업자 · 화면이 생기면 `docker-compose.yml`에 추가해서, `docker compose up -d` 하나로 전부 뜨게 만들어요.
