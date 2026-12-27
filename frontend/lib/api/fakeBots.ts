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

async function readCookie(name: string): Promise<string | undefined> {
  if (typeof window === "undefined") {
    const { cookies } = await import("next/headers");
    return (await cookies()).get(name)?.value;
  }
  const row = document.cookie.split("; ").find((text) => text.startsWith(`${name}=`));
  return row?.slice(name.length + 1);
}

export const addedBots = async () => parse(await readCookie(COOKIE));

/** 예시를 많이 넣고 보는 중인지. 메뉴의 "예시 데이터"를 눌러 바꿔요 (SampleSwitch) */
const MANY = "fake-many";
export const isMany = async () => (await readCookie(MANY)) === "1";
export function setMany(on: boolean) {
  document.cookie = `${MANY}=${on ? 1 : 0}; path=/; SameSite=Lax`;
}

export function saveBots(bots: AddedBot[]) {
  document.cookie = `${COOKIE}=${encodeURIComponent(JSON.stringify(bots))}; path=/; SameSite=Lax`;
}
