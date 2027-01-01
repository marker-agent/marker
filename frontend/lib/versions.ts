// 이전 버전과 비교: 같은 테스트 케이스끼리 판정을 견줘요. 서버의 /compare는 바뀐 것의 번호만 줘서 브라우저에서 계산해요.
import type { Report, ReportTurn } from "@/lib/api";
import { isScored } from "@/lib/labels";

const RANK = { wrong: 0, missed: 0, partial: 1, correct: 2 };

export const CHANGES = { better: "개선", worse: "회귀", same: "그대로" };
export type Change = keyof typeof CHANGES;

export type Versus = {
  version: string;
  /** 두 평가에 다 있고 둘 다 채점한 테스트 케이스 수 */
  both: number;
  correct: [number, number]; // 그중 정답 수 [지난번, 이번]
  count: Record<Change, number>;
  beforeOf: (turn: ReportTurn) => ReportTurn | undefined;
  changeOf: (turn: ReportTurn) => Change | null;
};

export function versus(before: Report, after: Report): Versus {
  const keyOf = (t: ReportTurn) => `${t.questionId}-${t.attempt}`;
  const old = new Map(before.turns.filter(isScored).map((turn) => [keyOf(turn), turn]));
  const beforeOf = (turn: ReportTurn) => old.get(keyOf(turn));
  const changeOf = (turn: ReportTurn): Change | null => {
    const from = beforeOf(turn)?.grade;
    if (!from || !turn.grade || !isScored(turn)) return null;
    const step = RANK[turn.grade] - RANK[from];
    return step > 0 ? "better" : step < 0 ? "worse" : "same";
  };
  const shared = after.turns.filter((turn) => changeOf(turn) !== null);
  const many = (change: Change) => shared.filter((turn) => changeOf(turn) === change).length;
  return {
    version: before.bot.version,
    both: shared.length,
    correct: [
      shared.filter((turn) => beforeOf(turn).grade === "correct").length,
      shared.filter((turn) => turn.grade === "correct").length,
    ],
    count: { better: many("better"), worse: many("worse"), same: many("same") },
    beforeOf,
    changeOf,
  };
}
