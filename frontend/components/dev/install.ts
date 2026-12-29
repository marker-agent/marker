// 설치 명령. 소개 · 설치 칸 · 사용 가이드가 같은 글자를 쓰게 한곳에 모아요 (agent/README.md와 같아야 해요).
const REPO = "git+https://github.com/marker-agent/marker@dev";

export const installCommand = (extras: string[] = []) =>
  `uv tool install --python 3.11 "marker[${["ui", ...extras].join(",")}] @ ${REPO}"`;

export const UV_WINDOWS =
  'powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"';
export const UV_UNIX = "curl -LsSf https://astral.sh/uv/install.sh | sh";
export const LINUX_WINDOW =
  "sudo apt install python3-gi python3-gi-cairo gir1.2-gtk-3.0 gir1.2-webkit2-4.1";
