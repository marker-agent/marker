// "2026-12-15T14:00:00+09:00" → "12/15 14:00". 어디서 열어도 한국 시간으로 보여 줘요.
const parts = new Intl.DateTimeFormat("en-GB", {
  timeZone: "Asia/Seoul",
  month: "numeric",
  day: "numeric",
  hour: "2-digit",
  minute: "2-digit",
});

export function shortDate(iso: string): string {
  const get = Object.fromEntries(
    parts.formatToParts(new Date(iso)).map((part) => [part.type, part.value]),
  );
  return `${get.month}/${get.day} ${get.hour}:${get.minute}`;
}

export const shortTime = (iso: string) => shortDate(iso).split(" ")[1];

const day = new Intl.DateTimeFormat("ko-KR", {
  timeZone: "Asia/Seoul",
  month: "long",
  day: "numeric",
  weekday: "long",
});

/** "오늘" · "어제" · "12월 15일 화요일" */
export function dayName(iso: string): string {
  const name = day.format(new Date(iso));
  const now = Date.now();
  if (now - Date.parse(iso) < 48 * 3600_000) {
    if (name === day.format(now)) return "오늘";
    if (name === day.format(now - 24 * 3600_000)) return "어제";
  }
  return name;
}

/** 좁은 목록에 쓰는 날짜: "오늘" · "어제" · "12/26" */
export function shortDay(iso: string): string {
  const name = dayName(iso);
  return name === "오늘" || name === "어제" ? name : shortDate(iso).split(" ")[0];
}
