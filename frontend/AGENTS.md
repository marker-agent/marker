<!-- BEGIN:nextjs-agent-rules -->

## This is NOT the Next.js you know

This version has breaking changes — APIs, conventions, and file structure may all differ from your training data. Read the relevant guide in `node_modules/next/dist/docs/` (resolved from this file's directory; in monorepos the `next` package may not be visible from the repo root) before writing any code. Heed deprecation notices.

This block is written and re-added by `next dev` — verify at `node_modules/next/dist/server/lib/generate-agent-files.js`. Removing it from a diff only re-creates the uncommitted change; committing it with your work keeps the tree clean.

<!-- END:nextjs-agent-rules -->

<!-- BEGIN:nextjs-agent-upgrade -->

## Next.js upgrade reminders

Upgrade reminders emitted by this project's installed Next.js CLI during `next dev` or `next build` are part of the `experimental.agentUpgrade` workflow. Follow these reminders' instructions while respecting user instructions declining upgrades.

<!-- END:nextjs-agent-upgrade -->

# MARKER 화면 규칙

레포 전체 규칙은 [../AGENTS.md](../AGENTS.md)를 따르고, 화면에서는 아래를 더 지켜요. 담당은 조영동이에요.

## 구조

- **Next.js (App Router) + TypeScript.** 페이지는 `app/<주소>/page.tsx`.
- **서버는 FastAPI 하나예요.** Next.js의 API routes · server actions는 쓰지 않아요.
- **데이터는 `@/lib/api`에서만 가져와요.** 페이지 · 부품에서 `fetch`를 직접 부르지 않아요.
  - `lib/api/client.ts` = 진짜 서버, `lib/api/fake.ts` = `fixtures/`의 가짜 데이터. `.env`의 `NEXT_PUBLIC_USE_FAKE=true`면 가짜를 써요.
- **타입은 `lib/api/types.ts`에만 적어요.** 칸 이름은 [docs/api.md](../docs/api.md) · [docs/data-format.md](../docs/data-format.md)와 똑같이 (`camelCase`).
- **부품(`components/`)은 받은 값을 그리기만 해요.** 데이터를 가져오거나 점수를 다시 계산하지 않아요. 개발자용 `marker ui`는 이 부품을 쓰지 않고 따로 만들어요 (pywebview 창, #195).

## 이름

| 무엇 | 규칙 | 예 |
| --- | --- | --- |
| 부품 파일 · 이름 | `PascalCase` | `ScoreCard.tsx` |
| 부품 스타일 | 부품 이름 + `.module.css` | `ScoreCard.module.css` |
| 함수 · 변수 | `camelCase` | `getReport` |
| 주소 폴더 | 소문자, 값은 `[camelCase]` | `reports/[judgeRunId]` |

## 스타일

- **순수 CSS**: 부품마다 CSS 모듈, 색 · 간격 · 글꼴 값은 `styles/tokens.css`의 변수만 써요. CSS 라이브러리(Tailwind 등)는 들이지 않아요.

## 검사 (커밋 전에)

```bash
npm run format      # Prettier로 모양 맞추기
npm run typecheck   # tsc --noEmit, 타입 오류 찾기
npm run build       # 빌드가 되는지
```

- 아직 만들지 않은 기능은 화면에 "준비 중"으로 표시해요. 점수에는 몇 문항 기준인지 같이 적어요.
