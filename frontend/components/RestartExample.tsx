"use client";
// 예시 데이터로 볼 때만: 새로고침(F5)하면 움직이는 예시를 처음부터 다시 보여 줘요.
import { useEffect } from "react";
import { useRouter } from "next/navigation";

let checked = false; // 화면을 새로 불러왔을 때 한 번만 봐요

export default function RestartExample({ runId }: { runId: number }) {
  const router = useRouter();
  useEffect(() => {
    if (checked) return;
    checked = true;
    const [load] = performance.getEntriesByType("navigation") as PerformanceNavigationTiming[];
    const here = new URL(load?.name ?? "", location.href).pathname === location.pathname;
    if (load?.type === "reload" && here) router.replace(`/runs/latest?again=${runId}`);
  }, [router, runId]);
  return null;
}
