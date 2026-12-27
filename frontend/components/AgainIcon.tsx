// "다시 검사" 옆의 한 바퀴 도는 화살표. 글자에 마우스를 올리면 한 바퀴만 돌아요 (ui.module.css의 .go).
import ui from "./ui.module.css";

export default function AgainIcon() {
  return (
    <svg aria-hidden="true" viewBox="0 0 20 20" width="16" height="16" className={ui.again}>
      <path d="M16.5 10a6.5 6.5 0 1 1-1.9-4.6L17 7.8M17 3.5v4.3h-4.3" />
    </svg>
  );
}
