// 이 브라우저에만 적어 두는 화면 설정: 테마 · 글꼴 · 글자 크기 · 촘촘하게. 설정 › 화면에서 바꿔요.
export type Look = {
  theme: "light" | "darcula" | "dark";
  font: keyof typeof FONTS;
  size: number; // 16이 기본. 글자만이 아니라 화면 전체가 같이 커져요
  dense: boolean;
};

export const THEMES = { light: "Light", darcula: "Darcula", dark: "Dark+" } as const;
export const FONTS = {
  pretendard: ["Pretendard · 기본", "var(--font-work-sans)"],
  noto: ["본고딕 (Noto Sans KR)", "var(--font-noto-kr)"],
  system: ["컴퓨터 기본 글꼴 (맑은 고딕 등)", "'Malgun Gothic'"],
} as const;
export const SIZES = [
  [13, "13 · 작게"],
  [14, "14"],
  [15, "15"],
  [16, "16 · 기본"],
  [18, "18 · 크게"],
  [20, "20 · 아주 크게"],
] as const;

export const BASIC: Look = { theme: "light", font: "pretendard", size: 16, dense: false };
const KEY = "mk-look";

export function readLook(): Look {
  try {
    return { ...BASIC, ...JSON.parse(localStorage.getItem(KEY) ?? "{}") };
  } catch {
    return BASIC;
  }
}

/** html에 붙여 두면 tokens.css와 layout.module.css가 가져다 써요 */
export function wear({ theme, font, size, dense }: Look) {
  const { dataset, style } = document.documentElement;
  dataset.look = theme;
  dataset.dense = String(dense);
  style.setProperty("--work-size", String(size / 16));
  style.setProperty("--work-font", (FONTS[font] ?? FONTS.pretendard)[1]);
}

export function keepLook(look: Look) {
  wear(look);
  try {
    localStorage.setItem(KEY, JSON.stringify(look));
  } catch {
    // 저장이 막힌 브라우저에서는 새로고침하면 기본으로 돌아가요
  }
}

/** 화면이 처음 그려지기 전에 입혀요. 나중에 하면 밝은 화면이 한 번 번쩍여요 */
export const FIRST_LOOK = `try{const l=JSON.parse(localStorage.getItem("${KEY}")||"{}"),h=document.documentElement;
h.dataset.look=l.theme||"light";h.dataset.dense=String(!!l.dense);h.style.setProperty("--work-size",String((l.size||16)/16));
h.style.setProperty("--work-font",${JSON.stringify(Object.fromEntries(Object.entries(FONTS).map(([k, [, v]]) => [k, v])))}[l.font]||"var(--font-work-sans)")}catch{}`;

/** 지금 화면이 몇 배로 그려져 있는지. 마우스로 너비를 끌 때 써요 */
export const scaleNow = () =>
  (window.matchMedia("(max-width: 1100px)").matches ? 1 : 0.9) *
  (Number(document.documentElement.style.getPropertyValue("--work-size")) || 1);
