// 가짜 모드에서 화면으로 등록한 봇. 서버와 브라우저가 같이 보도록 쿠키에 적고, 브라우저를 닫으면 사라져요.
// 쿠키는 4KB까지라, 주소 · 설명서는 최근에 등록한 봇 것만 들어가는 만큼 적어요.
import type { Bot } from "./types";

/** addedAt: 등록한 시각(초). 번호가 같은 옛날 봇의 검사와 섞이지 않게 해요 */
type AddedBot = Bot & { addedAt: number };

const COOKIE = "fake-bots";

const parse = <T>(value: string | undefined): T[] => {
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

export const addedBots = async () => parse<AddedBot>(await readCookie(COOKIE));

/** 등록할 때 적은 주소와 설명서 */
export type BotInfo = Required<Pick<Bot, "botId" | "endpoint" | "profile">>;
const INFO = "fake-bot-info";
const INFO_MAX = 3500;
export const addedInfo = async () => parse<BotInfo>(await readCookie(INFO));

export function saveInfo(added: BotInfo, before: BotInfo[]) {
  const pack = (rows: BotInfo[]) => encodeURIComponent(JSON.stringify(rows));
  const cut = (max: number): BotInfo => ({
    ...added,
    profile:
      added.profile &&
      Object.fromEntries(
        Object.entries(added.profile).map(([key, text]) => [
          key,
          text.length > max ? `${text.slice(0, max)}…` : text,
        ]),
      ),
  });
  // 혼자서도 안 들어가면 글을 짧게 잘라요
  const mine = [4000, 200, 80].map(cut).find((row) => pack([row]).length <= INFO_MAX) ?? cut(20);
  const rows = [mine, ...before];
  while (rows.length > 1 && pack(rows).length > INFO_MAX) rows.pop();
  document.cookie = `${INFO}=${pack(rows)}; path=/; SameSite=Lax`;
}

/** 예시를 많이 넣고 보는 중인지. 메뉴의 "예시 데이터"를 눌러 바꿔요 (SampleSwitch) */
const MANY = "fake-many";
export const isMany = async () => (await readCookie(MANY)) === "1";
export function setMany(on: boolean) {
  document.cookie = `${MANY}=${on ? 1 : 0}; path=/; SameSite=Lax`;
}

export function saveBots(bots: AddedBot[]) {
  document.cookie = `${COOKIE}=${encodeURIComponent(JSON.stringify(bots))}; path=/; SameSite=Lax`;
}

/** 멈춘 평가 몇 개만 적어요 */
const STOPS = "fake-stops";
export const stoppedRuns = async () =>
  Object.fromEntries(parse<[number, number]>(await readCookie(STOPS)));
export function saveStop(runId: number, done: number, before: Record<number, number>) {
  const rows = [...Object.entries(before).map(([id, n]) => [Number(id), n]), [runId, done]];
  document.cookie = `${STOPS}=${encodeURIComponent(JSON.stringify(rows.slice(-10)))}; path=/; SameSite=Lax`;
}
