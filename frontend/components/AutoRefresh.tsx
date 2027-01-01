"use client";
// 검사가 도는 동안 몇 초마다 화면의 데이터만 새로 가져와요 (서버에 실시간 연결이 아직 없어서 폴링해요).
// 앞에서 부른 것이 끝난 뒤에 다시 세요. 답이 느릴 때 겹쳐 부르면 화면이 영영 안 바뀌어요.
import { useEffect, useTransition } from "react";
import { useRouter } from "next/navigation";

export default function AutoRefresh({ seconds }: { seconds: number }) {
  const router = useRouter();
  const [loading, startTransition] = useTransition();
  useEffect(() => {
    if (loading) return;
    const timer = setInterval(() => {
      if (!document.hidden) startTransition(() => router.refresh());
    }, seconds * 1000);
    return () => clearInterval(timer);
  }, [router, seconds, loading]);
  return null;
}
