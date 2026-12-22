// 아직 안 만든 화면. AGENTS.md 규칙대로 "준비 중"이라고 솔직하게 보여 줘요.
import ui from "./ui.module.css";

export default function ComingSoon({ title }: { title: string }) {
  return (
    <div>
      <h1 className={ui.title}>{title}</h1>
      <p>준비 중이에요. 곧 만들 화면이에요.</p>
    </div>
  );
}
