// 버튼을 눌렀다가 실패했을 때 보여 줄 말. 서버가 준 message를 쓰고, 어려운 것만 쉬운 말로 바꿔요.
const EASY: Record<string, string> = {
  not_built: "이 기능은 서버에서 아직 준비 중이에요.",
  network: "서버에 연결하지 못했어요. 잠시 뒤에 다시 해 주세요.",
  queue_unavailable: "평가를 맡길 곳(작업 큐)에 연결하지 못해서 시작하지 못했어요.",
  stop_not_supported: "올린 테스트 케이스로 하는 평가는 도중에 멈출 수 없어요.",
  bot_version_taken:
    "같은 이름과 버전의 봇이 이미 있어요. 내용을 고쳤다면 버전 이름을 바꿔 주세요.",
  bot_bad_response: "봇이 답했는데, 답이 어느 칸에 있는지 찾지 못했어요.",
  bot_unreachable: "봇 주소에 연결하지 못했어요. 주소가 맞는지, 봇이 켜져 있는지 확인해 주세요.",
};

type Failure = { code?: string; message?: string } | undefined;

// 평가가 멈춘 까닭 (api.md "진행"의 failReason · stopReason)
const STOPPED: Record<string, string> = {
  user: "멈추기를 눌러서 여기까지만 평가했어요.",
  time_limit: "2시간이 지나서 여기까지만 평가했어요.",
  results_not_saved: "결과 일부를 저장하지 못했어요. 저장된 것만 보여 드려요.",
  worker_killed: "서버에서 평가가 중간에 끊겼어요. 다시 평가해 주세요.",
  stale_running: "너무 오래 걸려서 평가를 끝냈어요. 다시 평가해 주세요.",
  bot_no_answer: "봇이 한 번도 답하지 않았어요. 봇이 켜져 있는지 확인해 주세요.",
  judge_failed: "봇은 답했는데 채점하지 못했어요. 잠시 뒤에 다시 평가해 주세요.",
  budget_exceeded: "예산이 떨어져서 평가를 시작하지 못했어요.",
  file_missing: "올린 문서가 서버에 없어요. PDF를 다시 올려 주세요.",
  bot_not_connectable: "봇 주소에 연결하지 못했어요. 주소를 확인해 주세요.",
  queue_unavailable: "평가를 맡길 곳(작업 큐)에 연결하지 못해서 시작하지 못했어요.",
};

/** 평가가 왜 멈췄는지. 모르는 까닭이면 지어내지 않고 멈췄다고만 해요 */
export const runStopped = (reason?: string | null): string =>
  STOPPED[reason ?? ""] ?? "평가가 중간에 멈췄어요. 다시 평가해 주세요.";

/** 끝났지만 덜 채점한 까닭. 없으면 null */
export function unfinished(
  incomplete?: { reason: string; planned: number; graded: number } | null,
): string | null {
  if (!incomplete) return null;
  const { reason, planned, graded } = incomplete;
  if (reason === "budget_exceeded")
    return `예산이 떨어져 ${planned}개 중 ${graded}개만 채점했어요.`;
  if (reason === "judge_failed") return "채점하지 못한 테스트 케이스가 있어요. 점수에서는 뺐어요.";
  if (reason === "audit_budget_exceeded")
    return "예산이 없어서 정답이 맞는지 다시 확인하는 단계는 하지 못했어요.";
  return "본 평가 뒤의 추가 단계 일부를 하지 못했어요. 정답률에는 영향이 없어요.";
}

/** 봇이 돌려준 에러 번호. 서버가 따로 주지 않아서 message("봇이 422 에러를 …")에서 읽어요 */
const botStatus = (error: Failure) =>
  error?.code === "bot_error" ? error.message?.match(/\d{3}/)?.[0] : undefined;

/** 연결이 안 된 까닭이 칸 이름이면 어느 칸인지. 주소가 틀렸거나 봇이 꺼진 것은 null */
export function wrongField(error: Failure): "question" | "answer" | null {
  if (error?.code === "bot_bad_response") return "answer";
  return ["400", "422"].includes(botStatus(error) ?? "") ? "question" : null;
}

export function errorText(error: Failure): string {
  // code가 없으면 우리 서버가 준 에러가 아니에요 (인터넷이 끊김 등)
  if (!error?.code) return EASY.network;
  if (wrongField(error) === "question") return "봇에 연결됐는데, 봇이 질문을 알아보지 못했어요.";
  const status = botStatus(error);
  if (status) return `봇이 에러(${status})를 냈어요. 주소가 맞는지 봇을 만든 분에게 물어보세요.`;
  return EASY[error.code] ?? error.message ?? EASY.network;
}
