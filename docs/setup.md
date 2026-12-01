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

## 앞으로

기술 스택이 정해지면(W2) API 서버·작업자·화면도 `docker-compose.yml`에 추가해서, `docker compose up -d` 하나로 전부 뜨게 만들어요.
