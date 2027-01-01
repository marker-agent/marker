"use client";
// 데이터를 못 가져왔을 때. 에러 화면은 Next.js 규칙상 브라우저에서 그려야 해요.
import Link from "next/link";
import Notice from "@/components/Notice";
import ui from "@/components/ui.module.css";
import Skeleton from "@/components/Skeleton";
import { useStaleReload } from "@/components/useStaleReload";

export default function AppError({ error, retry }: { error: unknown; retry: () => void }) {
  if (useStaleReload(error)) return <Skeleton />;
  return (
    <div role="alert" style={{ display: "contents" }}>
      <Notice
        title="내용을 불러오지 못했어요"
        text="잠시 뒤에 다시 불러와 주세요. 계속 안 되면 서버가 멈춘 것일 수 있어요."
        memo="어, 여기서 끊겼어요"
        drawn={42}
      >
        <button type="button" className={ui.btnDark} onClick={() => retry()}>
          다시 불러오기
        </button>
        <Link href="/bots" className={ui.btn}>
          내 봇으로 가기
        </Link>
      </Notice>
    </div>
  );
}
