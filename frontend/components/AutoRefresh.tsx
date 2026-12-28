"use client";
// 검사가 도는 동안 몇 초마다 화면의 데이터만 새로 가져와요 (서버에 실시간 연결이 아직 없어서 폴링해요).
import { useEffect } from "react";
import { useRouter } from "next/navigation";

export default function AutoRefresh({ seconds }: { seconds: number }) {
  const router = useRouter();
  useEffect(() => {
    const timer = setInterval(() => {
      if (!document.hidden) router.refresh();
    }, seconds * 1000);
    return () => clearInterval(timer);
  }, [router, seconds]);
  return null;
}
