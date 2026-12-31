// 버튼을 눌렀다가 실패했을 때 보여 줄 말. 서버가 준 message를 쓰고, 어려운 것만 쉬운 말로 바꿔요.
const EASY: Record<string, string> = {
  not_built: "이 기능은 서버에서 아직 준비 중이에요.",
  network: "서버에 연결하지 못했어요. 잠시 뒤에 다시 해 주세요.",
  queue_unavailable: "검사를 맡길 곳(작업 큐)에 연결하지 못해서 시작하지 못했어요.",
  stop_not_supported: "이 검사는 도는 중에 멈출 수 없어요. 끝날 때까지 기다려 주세요.",
  bot_version_taken:
    "같은 이름과 버전의 봇이 이미 있어요. 내용을 고쳤다면 버전 이름을 바꿔 주세요.",
  bot_bad_response: "봇이 답했는데, 답이 어느 칸에 있는지 찾지 못했어요.",
  bot_unreachable: "봇 주소에 연결하지 못했어요. 주소가 맞는지, 봇이 켜져 있는지 확인해 주세요.",
};

type Failure = { code?: string; message?: string } | undefined;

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
