"use client";
// 실시간 테스트의 "멈추기". 멈추면 이어서 할 수 없어서 한 번 더 물어봐요.
import { useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { stopRun } from "@/lib/api";
import { errorText } from "@/lib/errorText";
import Modal from "./Modal";
import ui from "./ui.module.css";

export default function StopRun({ runId }: { runId: number }) {
  const router = useRouter();
  const dialog = useRef<HTMLDialogElement>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function stop() {
    setBusy(true);
    setError("");
    try {
      await stopRun(runId);
    } catch (e) {
      // 누르는 사이에 끝났으면 멈출 것이 없으니, 끝난 화면을 보여 줘요
      if (e?.code !== "run_already_finished") {
        setError(errorText(e));
        setBusy(false);
        return;
      }
    }
    router.refresh(); // 화면이 "멈추는 중"이나 "멈춤"으로 바뀌면 이 버튼과 창은 같이 사라져요
  }

  return (
    <>
      <button type="button" className={ui.btn} onClick={() => dialog.current.showModal()}>
        멈추기
      </button>
      <Modal ref={dialog} title="검사를 멈출까요?" size="small" onClose={() => setError("")}>
        <p>지금까지 채점한 결과는 남아요. 멈춘 검사는 이어서 할 수 없어요.</p>
        {error && <p role="alert">{error}</p>}
        <div className={ui.actions}>
          <button type="button" className={ui.btnDark} disabled={busy} onClick={stop}>
            {busy ? "멈추는 중" : "멈추기"}
          </button>
          <button type="button" className={ui.btn} onClick={() => dialog.current.close()}>
            계속 검사하기
          </button>
        </div>
      </Modal>
    </>
  );
}
