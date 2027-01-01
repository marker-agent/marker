// 서버가 주는 영어 이름 → 화면에 보여 줄 쉬운 말. 여러 화면이 같이 써요.
// 웹에는 m 번호 · Jev · 재현율 같은 말을 쓰지 않아요 (개발자용 marker ui에서만).
import type { Caution, CauseCode, QuestionType, ReportTurn, Skill, Verdict } from "@/lib/api";

export const TYPE_NAMES: Record<QuestionType, string> = {
  short: "바로 찾기",
  condition: "조건 따지기",
  trap: "문서에 없는 것",
  ambiguous: "애매한 질문",
  false_premise: "틀린 말 바로잡기",
};

/** 문서로 만든 질문의 종류 (합의 전). 질문 확인 화면은 이 순서대로 보여 줘요 */
export const SKILL_NAMES: Record<Skill, string> = {
  "직접 확인": "바로 찾기",
  "조건 적용": "조건 따지기",
  "예외 판단": "예외 찾기",
  "근거 연결": "두 곳 잇기",
  "전제 교정": "틀린 말 바로잡기",
  "문서에 없음": "문서에 없는 것",
};

/** 고칠 답 4가지. 키는 서버의 verdict 그대로예요. name = 무엇이 틀렸나, advice = 어떻게 고치나 */
export const FIXES = {
  hallucination: { name: "지어낸 답", advice: "모르면 모른다고 말하게 해 주세요" },
  contradiction: {
    name: "문서와 다른 답",
    advice: "기간과 금액은 문서에 적힌 그대로 말하게 해 주세요",
  },
  missed: {
    name: "문서에 있는데 모른다고 한 답",
    advice: "문서를 더 넓게 찾아보게 해 주세요",
  },
  partial: { name: "일부를 빠뜨린 답", advice: "숫자와 조건까지 같이 말하게 해 주세요" },
};
export type FixKey = keyof typeof FIXES;

export function isFixKey(value: string | null): value is FixKey {
  return value !== null && Object.hasOwn(FIXES, value);
}

/** 틀린 원인 6가지 (평가 화면) */
export const CAUSES: Record<CauseCode, string> = {
  not_found: "검색 실패",
  misused: "근거 오용",
  made_up: "환각",
  document: "문서 문제",
  blocked: "봇 규칙",
  unknown: "원인 불명",
};

/** 원인마다 먼저 볼 곳. 원인 불명은 짐작하지 않아요 */
export const FIX_PLACES: Partial<Record<CauseCode, string>> = {
  not_found: "문서 나누기, 검색 개수",
  misused: "답변 프롬프트 (찾은 글을 그대로 옮기게)",
  made_up: "답변 프롬프트 (문서에 없으면 모른다고 하게)",
  blocked: "답을 막는 거절 규칙",
  document: "문서 내용",
};

/** 맞는 답. 정답이 따로 없으면 원문 문장이 정답이에요 */
export function rightAnswer(turn: ReportTurn): string {
  if (turn.expectedAnswer) return turn.expectedAnswer;
  if (turn.evidence) return turn.evidence.text;
  if (turn.type === "trap") return "문서에 없는 내용이라 모른다고 해야 맞아요";
  return "비교할 정답을 찾지 못했어요";
}

/** 고칠 답 = 오답(wrong + missed) + 부분 */
export function needsFix(turn: ReportTurn): boolean {
  return turn.grade === "wrong" || turn.grade === "missed" || turn.grade === "partial";
}

/** 점수에 들어가는 문항인지. 에이전트 평가의 말 바꾸기 · 추가 질문 · 탐색은 목록에만 나와요 */
export const isScored = (turn: ReportTurn) => !turn.stage || turn.stage === "regression";

/** 답이 적힌 곳 */
export function sourceLabel(turn: ReportTurn): string {
  if (turn.evidence) return `${turn.evidence.filename} ${turn.evidence.page}쪽`;
  if (turn.type === "trap") return "문서에 없음";
  return "쪽 정보 없음"; // 근거를 못 찾은 답 (api.md: evidence가 null)
}

/** 결과 칩을 그리는 데 필요한 칸. 리포트 한 줄도, 진행 화면의 한 줄도 넣을 수 있어요 */
export type Graded = Pick<ReportTurn, "grade" | "verdict" | "excludedReason"> & {
  answer?: string | null;
};

/** 채점하지 못한 이유 */
export function ungradedLabel(turn: Graded): string {
  if (turn.answer === null) return "답을 못 받음";
  if (turn.excludedReason) return "점수에서 뺌";
  if (turn.verdict === "duplicate") return "앞 질문과 겹침";
  return "채점 못 함";
}

const CAUTIONS: Record<Caution["code"], string> = {
  style_issue: "말투가 안 맞음",
  off_question: "물은 것과 답이 다름",
};

/** 결과 옆에 붙는 딱지. 점수에는 안 들어가요 */
export function tagsOf(verdict: Verdict | null, cautions: Caution[]) {
  const tags = cautions.map((c) => ({ name: CAUTIONS[c.code], note: c.note }));
  if (verdict === "unknown_ok")
    tags.unshift({ name: "모른다고 잘 말함", note: "문서에 없는 내용이라 모른다고 한 게 맞아요." });
  return tags;
}
