"use client";
// 그리고 나서 다른 화면으로 넘어가요. 서버에서 redirect하면 넘어가는 동안 빈 화면이 보여서 이걸 써요.
import { useEffect, useTransition } from "react";
import { useRouter } from "next/navigation";

export default function GoTo({ href }: { href: string }) {
  const router = useRouter();
  const [, startTransition] = useTransition();
  useEffect(
    () =>
      startTransition(() => {
        router.replace(href);
        router.refresh(); // 왼쪽 평가 기록도 "지금"에서 끝난 결과로 바뀌게
      }),
    [router, href],
  );
  return null;
}
