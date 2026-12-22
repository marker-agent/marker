// 없는 번호의 리포트 · 문항을 열었을 때 (페이지에서 notFound()를 부르면 여기로 와요)
import Link from "next/link";
import Notice from "@/components/Notice";
import ui from "@/components/ui.module.css";

export default function NotFound() {
  return (
    <Notice
      title="찾는 결과가 없어요"
      text="지워졌거나 주소가 잘못됐을 수 있어요."
      memo="여긴 빈 쪽이에요"
      drawn={0}
    >
      <Link href="/bots" className={ui.btnDark}>
        내 봇으로 가기
      </Link>
    </Notice>
  );
}
