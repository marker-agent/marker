"use client";
// 데이터를 못 가져왔을 때. 에러 화면은 Next.js 규칙상 브라우저에서 그려야 해요.
import { useEffect, useState } from "react";
import Link from "next/link";
import Notice from "@/components/Notice";
import ui from "@/components/ui.module.css";
import Skeleton from "@/components/Skeleton";

const KEY = "marker-reloaded-at";

// 화면을 켜 둔 사이 새 버전이 올라가면 옛 코드 조각이 사라져서 나는 에러예요.
// 새로고침하면 풀리니 알아서 한 번 해 주고, 10초 안에 또 나면 멈춰요 (끝없이 새로고침하지 않게).
function shouldReload(error: unknown): boolean {
  if (!/ChunkLoadError|Failed to load chunk/.test(String(error))) return false;
  try {
    return Date.now() - Number(sessionStorage.getItem(KEY)) > 10_000;
  } catch {
    return false; // 저장소를 막아 둔 브라우저: 횟수를 셀 수 없으니 버튼만 보여 줘요
  }
}

export default function AppError({ error, retry }: { error: unknown; retry: () => void }) {
  const [reloading] = useState(() => shouldReload(error));

  useEffect(() => {
    if (!reloading) return;
    sessionStorage.setItem(KEY, String(Date.now()));
    window.location.reload();
  }, [reloading]);

  if (reloading) return <Skeleton />;
  return (
    <div role="alert" style={{ display: "contents" }}>
      <Notice
        title="내용을 불러오지 못했어요"
        text="잠시 뒤에 다시 불러와 주세요. 계속 안 되면 서버가 멈춘 것일 수 있어요."
        memo="어, 여기서 끊겼어요"
        drawn={42}
      >
        <button type="button" className={ui.btnDark} onClick={() => retry()}>
          다시 불러오기
        </button>
        <Link href="/bots" className={ui.btn}>
          내 봇으로 가기
        </Link>
      </Notice>
    </div>
  );
}
