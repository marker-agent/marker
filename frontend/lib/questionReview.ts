// 질문 확인 화면의 계산: 먼저 볼 질문 고르기, 고친 상태 이어 가기. 화면은 components/QuestionReview.tsx
import type { DraftQuestion, QuestionReview, ReviewEvent, Skill } from "@/lib/api";
import { SKILL_NAMES } from "@/lib/labels";

export const SKILLS = Object.keys(SKILL_NAMES) as Skill[];
const PER_SKILL = 2;

/** 질문 자리 하나. 다른 질문으로 바꿔도 자리는 그대로라 화면이 튀지 않아요 */
export type Slot = {
  slotId: string; // 처음 있던 질문의 번호
  first: boolean; // 먼저 보여 주는 12개인지
  question: DraftQuestion;
  checked: boolean;
  edited: boolean;
  swapped: boolean;
  dropped: boolean; // 바꿀 질문이 없어서 뺐는지
};

export type ReviewState = { slots: Slot[]; spares: DraftQuestion[]; history: ReviewEvent[] };

/** 종류마다 2개. 자신 없는 질문부터 고르고, 그다음은 아직 덜 나온 문서의 질문을 골라요 */
export function pickFirst(questions: DraftQuestion[]): Set<string> {
  const picked = new Set<string>();
  const used: Record<string, number> = {};
  const seen = (q: DraftQuestion) =>
    Math.max(0, ...q.quotes.map((quote) => used[quote.source] ?? 0));
  for (const skill of SKILLS) {
    for (let n = 0; n < PER_SKILL; n++) {
      const [next] = questions
        .filter((q) => q.skill === skill && !picked.has(q.questionId))
        .sort(
          (a, b) => Number(b.flags.length > 0) - Number(a.flags.length > 0) || seen(a) - seen(b),
        );
      if (!next) break;
      picked.add(next.questionId);
      for (const { source } of next.quotes) used[source] = (used[source] ?? 0) + 1;
    }
  }
  return picked;
}

export function startReview(questions: DraftQuestion[], spares: DraftQuestion[]): ReviewState {
  const first = pickFirst(questions);
  const slots = questions.map((question) => ({
    slotId: question.questionId,
    first: first.has(question.questionId),
    question,
    checked: false,
    edited: false,
    swapped: false,
    dropped: false,
  }));
  return { slots, spares, history: [] };
}

const patch = (state: ReviewState, slotId: string, change: Partial<Slot>): Slot[] =>
  state.slots.map((slot) => (slot.slotId === slotId ? { ...slot, ...change } : slot));

const content = ({ text, goldAnswer }: DraftQuestion) => ({ text, goldAnswer });

export function check(state: ReviewState, slotId: string, checked: boolean): ReviewState {
  return { ...state, slots: patch(state, slotId, { checked }) };
}

/** 고친 질문을 저장해요. documentAnswer는 정답이 문서와 달랐을 때만 넣어요 */
export function saveEdit(
  state: ReviewState,
  slotId: string,
  question: DraftQuestion,
  documentAnswer: string | null = null,
): ReviewState {
  const before = state.slots.find((slot) => slot.slotId === slotId).question;
  const event: ReviewEvent = {
    at: new Date().toISOString(),
    questionId: before.questionId,
    action: "edit",
    before: content(before),
    after: { questionId: question.questionId, ...content(question) },
    documentAnswer,
    keptOwnAnswer: documentAnswer !== null && documentAnswer !== question.goldAnswer,
  };
  return {
    ...state,
    slots: patch(state, slotId, { question, checked: true, edited: true }),
    history: [...state.history, event],
  };
}

/** 같은 종류의 예비 질문으로 바꿔요. 예비가 없으면 그 질문을 빼요 */
export function swap(state: ReviewState, slotId: string): ReviewState {
  const before = state.slots.find((slot) => slot.slotId === slotId).question;
  const spare = state.spares.find((q) => q.skill === before.skill) ?? null;
  const event: ReviewEvent = {
    at: new Date().toISOString(),
    questionId: before.questionId,
    action: spare ? "swap" : "drop",
    before: content(before),
    after: spare && { questionId: spare.questionId, ...content(spare) },
    documentAnswer: null,
    keptOwnAnswer: false,
  };
  return {
    slots: patch(
      state,
      slotId,
      spare
        ? { question: spare, checked: false, edited: false, swapped: true }
        : { checked: false, dropped: true },
    ),
    spares: state.spares.filter((q) => q !== spare),
    history: [...state.history, event],
  };
}

/** 먼저 보여 준 2개를 모두 바꾸거나 뺐으면, 이 종류는 나머지도 봐야 해요 */
export function needsMoreLook(slots: Slot[], skill: Skill): boolean {
  const first = slots.filter((slot) => slot.first && slot.question.skill === skill);
  return first.length > 0 && first.every((slot) => slot.swapped || slot.dropped);
}

export function toReview({ slots, history }: ReviewState): QuestionReview {
  const left = slots.filter((slot) => !slot.dropped);
  return {
    questions: left.map((slot) => slot.question),
    checkedIds: left.filter((slot) => slot.checked).map((slot) => slot.question.questionId),
    history,
  };
}

// ── 새로고침해도 고친 내용이 남게 이 브라우저 탭에 담아 둬요 ──

const key = (draftId: number) => `mk-review-${draftId}`;

export function loadReview(draftId: number): ReviewState | null {
  try {
    return JSON.parse(sessionStorage.getItem(key(draftId)));
  } catch {
    return null;
  }
}

export function keepReview(draftId: number, state: ReviewState) {
  try {
    sessionStorage.setItem(key(draftId), JSON.stringify(state));
  } catch {
    // 저장이 막힌 브라우저에서도 이 화면에서는 계속 쓸 수 있어요
  }
}
