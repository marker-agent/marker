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

## 화면 확인 목록 (PR 올리기 전에, 12/17)

화면을 만들거나 고쳤으면 PR 전에 아래를 봐요. 못 본 칸은 PR "어떻게 확인했나요"에 "안 봄"으로 적어요.

**언제: 커밋이나 푸시할 때 한 번만.** 화면을 조금씩 고치는 동안에는 매번 돌리지 않아요(테스트 · 스크린샷 · 측정 포함). 고치는 중에는 화면을 실시간으로 보며 맞추고, 다 끝나면 한 번에 확인해요.

**속도 · 캐시** (배포 뒤에 보는 칸은 배포 때)
- [ ] HTTP/2 · HTTP/3로 나가는지 (서버 · CDN 설정, 배포 때)
- [ ] `Cache-Control`이 파일마다 맞는지: 이름에 해시가 붙은 정적 파일은 길게, HTML · API는 짧게 또는 `no-cache`
- [ ] 다시 불렀을 때 `Last-Modified` · `ETag`로 `304`가 나오는지 (개발자 도구 › 네트워크)
- [ ] 첫 HTML이 압축 뒤 14KB 이하인지 (첫 왕복 한 번에 화면이 그려지는 크기)

**느린 환경**
- [ ] 보급형 기기: 개발자 도구에서 CPU 4배 느리게 하고 써 보기
- [ ] 느린 인터넷: 네트워크 "Slow 4G"로 한 번 써 보기. 기다리는 동안 빈 화면이 아니라 "불러오는 중"이 보이는지
- [ ] 애니메이션은 `transform` · `opacity`만 움직이기 (`width` · `top` · `margin`을 움직이면 버벅임)
- [ ] 화면을 떠나거나 다시 부르면 진행 중인 요청을 `AbortController`로 취소하는지

**화면 크기 · 글자**
- [ ] 모바일(360px)에서 안 깨지는지, 가로 스크롤이 생기지 않는지
- [ ] 여러 화면 크기(360 · 768 · 1280 · 1920)에서 보기
- [ ] 브라우저 글자 200%에서 글자가 잘리거나 겹치지 않는지 (크기는 `px` 고정보다 `rem`)

**브라우저**
- [ ] 메뉴 · 탭 · 필터를 바꾸면 주소가 바뀌고, 브라우저 뒤로가기가 이전 화면으로 가는지

**접근성**
- [ ] 태그를 용도에 맞게: 누르면 일하는 건 `<button>`, 다른 곳으로 가는 건 `<a>`, 제목은 `<h1>`부터 순서대로, 목록은 `<ul>` · 표는 `<table>`
- [ ] 그림마다 `alt`: 뜻이 있는 그림은 내용을 적고, 꾸밈 그림은 `alt=""`
- [ ] 색 대비: 본문 글자 4.5:1 이상, 큰 글자 · 아이콘 3:1 이상. 판정 색(빨강 · 노랑)만으로 뜻을 전하지 않고 글자(정답 · 부분 · 오답)도 같이
- [ ] tab만으로 모든 링크 · 버튼 · 입력칸에 갈 수 있고, 지금 어디 있는지 포커스 테두리가 보이는지
- [ ] 모든 입력칸에 `<label>` (자리 표시 글자 `placeholder`는 라벨 대신이 아님)

**이름** (배포하기 전에)
- [ ] 페이지 제목 · 글 · 이미지에 팀원 이름과 본인 이름이 안 보이는지

## 검사 (커밋 전에)

```bash
npm run format      # Prettier로 모양 맞추기
npm run typecheck   # tsc --noEmit, 타입 오류 찾기
npm run build       # 빌드가 되는지
```

- 아직 만들지 않은 기능은 화면에 "준비 중"으로 표시해요. 점수에는 몇 문항 기준인지 같이 적어요.
