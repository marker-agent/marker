"use client";
// 제목 위의 "← 리포트". 표에서 눌러 들어왔으면 보던 쪽 · 거르기 · 자리로 돌아가요.
import { useLayoutEffect } from "react";
import { PageLink } from "./PageSwap";
import ui from "./ui.module.css";

type Spot = { path: string; url: string; y: number };
let left: Spot | null = null; // 표에서 떠난 자리. 새로고침하면 잊어요
let returning: Spot | null = null;

/** 표에서 한 줄을 눌러 떠날 때 불러요 */
export function rememberSpot() {
  const { pathname, search } = window.location;
  left = { path: pathname, url: pathname + search, y: window.scrollY };
  returning = null;
}

/** 돌아온 화면에서 보던 자리로 내려요 */
export function useReturnToSpot(path: string) {
  useLayoutEffect(() => {
    if (returning?.path === path) window.scrollTo({ top: returning.y, behavior: "instant" });
    returning = null;
  }, [path]);
}

export default function BackLink({ href, children }: { href: string; children: string }) {
  const spot = left?.path === href ? left : null;
  return (
    <PageLink
      href={spot?.url ?? href}
      scroll={!spot}
      className={ui.back}
      onClick={(event) => {
        if (!event.ctrlKey && !event.metaKey && !event.shiftKey) returning = spot;
      }}
    >
      ← {children}
    </PageLink>
  );
}
