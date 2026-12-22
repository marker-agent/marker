// 서버에 아직 없는 기능의 화면. AGENTS.md 규칙대로 "준비 중"이라고 솔직하게 보여 줘요.
import Notice from "./Notice";

export default function ComingSoon({ title }: { title: string }) {
  return (
    <Notice
      title={`${title} 화면은 준비 중이에요`}
      text="서버가 이 기능을 주기 시작하면 바로 보여요."
      memo="아직 쓰는 중"
      drawn={24}
    />
  );
}
