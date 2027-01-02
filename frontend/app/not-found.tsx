// 없는 주소로 들어왔을 때. 앱 안의 없는 번호는 (app)/not-found.tsx가 보여 줘요
import Link from "next/link";
import Notice from "@/components/Notice";
import ui from "@/components/ui.module.css";

export const metadata = { title: "없는 페이지 · MARKER" };

export default function NotFound() {
  return (
    <main style={{ display: "grid", alignItems: "center", minHeight: "100svh" }}>
      <Notice
        title="없는 페이지예요"
        text="주소가 바뀌었거나 잘못 적혔을 수 있어요."
        memo="여긴 빈 쪽이에요"
        drawn={0}
      >
        <Link href="/check" className={ui.btnDark}>
          처음으로 가기
        </Link>
      </Notice>
    </main>
  );
}
