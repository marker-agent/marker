"use client";
// 데이터를 못 가져왔을 때. 에러 화면은 Next.js 규칙상 브라우저에서 그려야 해요.
import { useEffect } from "react";
import { usePathname } from "next/navigation";
import Skeleton from "@/components/Skeleton";
import { useStaleReload } from "@/components/useStaleReload";
import Lost from "@/components/work/Lost";

export default function WorkError({ error, retry }: { error: unknown; retry: () => void }) {
  const stale = useStaleReload(error);
  const going = usePathname().startsWith("/runs/");
  // 평가하는 동안 서버가 잠깐 못 받은 것일 수 있어요. 지켜보던 화면이 멈추지 않게 다시 불러와요
  useEffect(() => {
    if (!going || stale) return;
    const timer = setInterval(() => !document.hidden && retry(), 5000);
    return () => clearInterval(timer);
  }, [going, stale, retry]);

  if (stale) return <Skeleton />;
  return (
    <Lost
      title="내용을 불러오지 못했어요"
      text="잠시 뒤에 다시 불러와 주세요. 계속 안 되면 서버가 멈춘 것일 수 있어요."
      onRetry={() => retry()}
    />
  );
}
