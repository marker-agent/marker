"use client";
// 데이터를 못 가져왔을 때. 에러 화면은 Next.js 규칙상 브라우저에서 그려야 해요.
import ui from "@/components/ui.module.css";

export default function AppError({ retry }: { error: unknown; retry: () => void }) {
  return (
    <div role="alert">
      <h1 className={ui.title}>내용을 불러오지 못했어요</h1>
      <p>잠시 뒤에 다시 해 주세요. 계속 안 되면 서버가 멈춘 것일 수 있어요.</p>
      <button type="button" className={ui.btn} onClick={() => retry()}>
        다시 불러오기
      </button>
    </div>
  );
}
