# frontend

MARKER 화면이에요. **Next.js (App Router)** 로 만들어요. 담당은 조영동이에요.

- 서버는 FastAPI 하나예요. 화면은 Next.js의 API routes · server actions를 쓰지 않고, [docs/api.md](../docs/api.md)의 서버 API만 불러요.
- 가짜 데이터로 먼저 만들고, 서버가 나오면 진짜 API로 바꿔요 (`NEXT_PUBLIC_USE_FAKE`).
- 부품은 화면만 그리고, 데이터는 `lib/api/`에서만 가져와요. 개발자용 `marker ui`는 이 화면과 따로 만들어요 (pywebview 창, #195).

## 시작

```bash
cd frontend
npm install
cp .env.example .env.local   # 가짜 데이터로 시작 (NEXT_PUBLIC_USE_FAKE=true)
npm run dev                  # http://localhost:3000
```

규칙과 검사 명령은 [AGENTS.md](AGENTS.md)를 보세요.
