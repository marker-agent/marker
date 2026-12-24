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
