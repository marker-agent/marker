import { useEffect, useState } from "react";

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

/** 새로고침하는 중이면 true */
export function useStaleReload(error: unknown): boolean {
  const [reloading] = useState(() => shouldReload(error));

  useEffect(() => {
    if (!reloading) return;
    sessionStorage.setItem(KEY, String(Date.now()));
    window.location.reload();
  }, [reloading]);

  return reloading;
}
