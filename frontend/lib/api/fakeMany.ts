// "예시 많이"로 볼 때의 데이터. 목록이 길거나 값이 까다로울 때 화면이 깨지지 않는지 보려고 만들어요.
// 전부 규칙대로 지어낸 것이라 열 때마다 같아요. 가짜 모드(fake.ts)에서만 불러요.
import type { Bot, BotProfile, DocumentRow, Grade, ReportTurn, RunStatus } from "./types";

const PLACES = [
  "도서관", "박물관", "체육관", "수영장", "문화센터", "주민센터", "보건소", "미술관", "과학관", "캠핑장",
  "공원", "주차장", "어린이집", "학교 급식", "기숙사", "콜택시", "분리수거", "여권", "전시회", "공연장",
  "동물병원", "자전거", "텃밭", "청년센터",
]; // prettier-ignore

const LONG_NAME =
  "우리 동네 작은 도서관과 문화센터와 체육관 이용 방법을 한꺼번에 알려 주는 아주 친절한 안내 챗봇";
const NO_SPACE = "NeighborhoodLibraryGuideChatbotForEveryBranchFinalVersionReallyFinal2";

type Kind = "zero" | "perfect" | "unjudged" | "noDocuments" | "never";
type Sample = { name: string; versions: string[]; kind?: Kind };

const SAMPLES: Sample[] = [
  { name: "도서관 안내봇", versions: Array.from({ length: 9 }, (_, i) => `v${i + 1}`) },
  { name: LONG_NAME, versions: ["v1", "v2"] },
  { name: NO_SPACE, versions: ["v1", "v2026.12.27-hotfix-질문다시쓰기-리랭커추가"] },
  { name: "다 틀리는 봇", versions: ["v1"], kind: "zero" },
  { name: "다 맞는 봇", versions: ["v1"], kind: "perfect" },
  { name: "채점을 못 한 봇", versions: ["v1"], kind: "unjudged" },
  { name: "문서 없는 봇", versions: ["v1"], kind: "noDocuments" },
  { name: "검사 안 한 봇", versions: ["v1"], kind: "never" },
  ...PLACES.slice(1).map((place, i) => ({
    name: `${place} 봇`,
    versions: i % 3 === 0 ? ["v1", "v2"] : ["v1"],
  })),
];

/** 다 적은 봇, 하나도 안 적은 봇, 아주 길게 적은 봇 */
function profileOf(name: string, kind?: Kind): BotProfile | null {
  if (kind === "noDocuments") return null;
  const place = name.replace(/ ?(안내)?봇$/, "");
  const rule = "해요체로 짧게 답해. 문서에 없으면 모른다고 해.";
  return {
    topic: name === LONG_NAME ? `${LONG_NAME}이 알려 주는 모든 것` : `${place} 이용 안내`,
    audience: `${place}을 처음 쓰는 사람`,
    instructions:
      name === LONG_NAME
        ? Array.from({ length: 12 }, (_, i) => `${i + 1}. ${rule}`).join("\n")
        : `너는 ${place} 안내원이야. ${rule}`,
  };
}

const FIRST_BOT = 100;
export type ManyBot = Bot & { kind?: Kind };
export const manyBots: ManyBot[] = SAMPLES.flatMap(({ name, versions, kind }) =>
  versions.map((version) => ({ name, version, kind })),
).map((bot, i) => ({
  ...bot,
  botId: FIRST_BOT + i,
  documentsChanged: i % 7 === 3,
  endpoint: `https://bot-${FIRST_BOT + i}.example.com/chat`,
  profile: profileOf(bot.name, bot.kind),
}));

const FIRST_SET = 10;
export type ManySet = { questionSetId: number; name: string; total: number };
export const manySets: ManySet[] = Array.from({ length: 30 }, (_, i) => ({
  questionSetId: FIRST_SET + i,
  name:
    i === 0
      ? "질문 300개 시험지"
      : i === 1
        ? "2026년 12월 넷째 주에 도서관과 문화센터와 체육관 문서를 모두 섞어 만든 아주 긴 이름의 시험지"
        : i === 2
          ? "library_culture_gym_combined_exam_sheet_2026_12_27_final_v3"
          : `${PLACES[i % PLACES.length]} 시험지${i >= PLACES.length ? " 2" : ""}`,
  total: i === 0 ? 300 : 5 + ((i * 7) % 36),
}));

export type ManyRun = {
  id: number;
  bot: ManyBot;
  set: ManySet;
  status: RunStatus;
  done: number; // 채점이 끝난 질문 수
  startedAt: string;
};

const FIRST_RUN = 100;
const LAST = Date.parse("2026-12-27T09:40:00+09:00");
const HOUR = 3600_000;
const checked = manyBots.filter((bot) => bot.kind !== "never");

const latest = checked.filter((bot, i) => checked[i + 1]?.name !== bot.name);

/** 번호가 클수록 최근. 맨 뒤 몇 개는 기다리는 중 · 검사 중 · 멈춤이에요 */
export const manyRuns: ManyRun[] = Array.from({ length: 200 }, (_, i) => {
  const back = 199 - i; // 0이 가장 최근
  // 검사 중인 것은 그 봇의 지금 버전이에요
  const bot = back <= 6 ? latest[back] : checked[(back * 5) % checked.length];
  const set = manySets[back % 9 === 4 ? 0 : (back * 11) % manySets.length];
  const status: RunStatus =
    back === 0 ? "queued" : back <= 5 ? "running" : back === 6 ? "failed" : "done";
  const done = { queued: 0, running: Math.floor((set.total * (back - 1)) / 5), done: set.total };
  return {
    id: FIRST_RUN + i,
    bot,
    set,
    status,
    done: done[status] ?? Math.floor(set.total / 2),
    startedAt: new Date(LAST - back * 5 * HOUR - (back % 7) * 11 * 60_000).toISOString(),
  };
});

export const manyRun = (id: number) => manyRuns.find((run) => run.id === id);

const LONG_QUESTION =
  "어제 빌린 책을 오늘 다른 지점에 반납하고 싶은데 그 지점이 휴관일이면 무인 반납함에 넣어도 되는지, 넣으면 언제 반납한 것으로 처리되는지, 연체료는 어떻게 되는지 알려 주세요.";
const LONG_ANSWER = `${"무인 반납함은 휴관일에도 쓸 수 있고, 넣은 날짜로 반납 처리돼요. ".repeat(14)}자세한 것은 1층 안내 데스크에 물어보세요.`;
const NO_SPACE_ANSWER = `https://library.example.com/guide/${"return-box-and-late-fee-policy/".repeat(6)}`;

const GRADES: Grade[] = ["correct", "correct", "wrong", "correct", "partial", "correct", "missed"];
const VERDICTS = {
  correct: "grounded",
  partial: "partial",
  wrong: "contradiction",
  missed: "missed",
} as const;

/** 예시 질문(turns)을 돌려 쓰면서 번호 · 판정만 새로 붙여요. seed가 다르면 틀리는 질문이 달라요 */
export function manyTurns(
  turns: ReportTurn[],
  { questionSetId, total }: ManySet,
  seed: number,
  kind?: Kind,
): ReportTurn[] {
  return Array.from({ length: total }, (_, i) => {
    const turn = turns[(i + questionSetId) % turns.length];
    const fixed = { zero: "wrong", perfect: "correct", unjudged: null } as const;
    const grade: Grade | null =
      kind && kind in fixed
        ? fixed[kind]
        : i % 41 === 40
          ? null
          : GRADES[((i * 7919 + seed * 104_729) >> (i % 3)) % GRADES.length];
    const special = i % 20;
    return {
      ...turn,
      turnId: 1000 + i,
      questionId: `q${String(i + 1).padStart(3, "0")}`,
      question: special === 1 ? LONG_QUESTION : turn.question,
      answer:
        grade === null
          ? null
          : grade === "missed"
            ? "그건 이용 안내에서 찾지 못했어요."
            : special === 1
              ? LONG_ANSWER
              : special === 2
                ? NO_SPACE_ANSWER
                : turn.answer,
      grade,
      verdict: grade === null ? null : VERDICTS[grade],
      reason:
        grade === null ? "봇이 답하지 않음" : grade === "correct" ? "문서와 같음" : "문서와 다름",
      highlights: [],
      missingPoints: grade === "partial" ? ["연장은 한 번만 된다는 점"] : [],
      evidence:
        kind === "noDocuments"
          ? null
          : turn.evidence && {
              ...turn.evidence,
              filename: manyDocuments[(i * 3) % 60].filename,
              page: special === 3 ? 1734 : turn.evidence.page,
            },
      clarifyCount: 0,
      cautions: [],
    };
  });
}

export const manyDocuments: DocumentRow[] = Array.from({ length: 100 }, (_, i) => {
  const status: RunStatus =
    i % 17 === 5 ? "failed" : i % 19 === 7 ? "running" : i === 50 ? "queued" : "done";
  return {
    documentId: FIRST_BOT + i,
    filename:
      i === 0
        ? "전체_규정집_2026년판.pdf"
        : i === 1
          ? "우리 동네 작은 도서관과 문화센터와 체육관의 이용 시간과 요금과 환불 규정을 모두 모아 둔 안내문 최종본 (수정 3).pdf"
          : i === 2
            ? "library_culture_center_gym_opening_hours_fee_refund_policy_final_v3_signed.pdf"
            : `${PLACES[i % PLACES.length]}_안내_${i + 1}.pdf`,
    pages: status === "done" ? (i === 0 ? 1800 : 1 + ((i * 13) % 90)) : null,
    status,
  };
});
