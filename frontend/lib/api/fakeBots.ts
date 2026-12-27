// 가짜 모드에서 화면으로 등록한 봇. 서버와 브라우저가 같이 보도록 쿠키에 적고, 브라우저를 닫으면 사라져요.
// 이름과 버전만 적어요 (주소 · 지시문은 적지 않아요).
import type { Bot } from "./types";

/** addedAt: 등록한 시각(초). 번호가 같은 옛날 봇의 검사와 섞이지 않게 해요 */
type AddedBot = Bot & { addedAt: number };

const COOKIE = "fake-bots";

const parse = (value: string | undefined): AddedBot[] => {
  try {
    return value ? JSON.parse(decodeURIComponent(value)) : [];
  } catch {
    return [];
  }
};

export async function addedBots(): Promise<AddedBot[]> {
  if (typeof window === "undefined") {
    const { cookies } = await import("next/headers");
    return parse((await cookies()).get(COOKIE)?.value);
  }
  const row = document.cookie.split("; ").find((text) => text.startsWith(`${COOKIE}=`));
  return parse(row?.slice(COOKIE.length + 1));
}

export function saveBots(bots: AddedBot[]) {
  document.cookie = `${COOKIE}=${encodeURIComponent(JSON.stringify(bots))}; path=/; SameSite=Lax`;
}
