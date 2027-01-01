// 오판정 신고를 묻지 않고 바로 보낼지. 처음 신고할 때 동의하면 켜지고, 설정 › 개인정보에서 꺼요.
const KEY = "mk-report-ok";

export function autoReport(): boolean {
  try {
    return localStorage.getItem(KEY) === "1";
  } catch {
    return false;
  }
}

export function setAutoReport(on: boolean) {
  try {
    localStorage.setItem(KEY, on ? "1" : "0");
  } catch {
    // 저장이 막힌 브라우저에서는 신고할 때마다 물어봐요
  }
}
