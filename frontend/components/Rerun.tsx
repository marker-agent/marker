"use client";
// 내 봇 화면의 다시 검사. 같은 질문이면 끝난 뒤 지난 결과와 비교하고, 새 질문이면 질문 확인부터 해요.
import { useState } from "react";
import { useRouter } from "next/navigation";
import { canMakeQuestions, makeQuestions, startRun, type JudgeRun } from "@/lib/api";
import { errorText } from "@/lib/errorText";
import SoonButton from "./SoonButton";
import ui from "./ui.module.css";
import styles from "./Rerun.module.css";

type Props = {
  last: JudgeRun; // 마지막으로 끝난 검사
  documentsChanged: boolean;
};

export default function Rerun({ last, documentsChanged }: Props) {
  const { botId, questionSetId, judgeRunId } = last;
  const router = useRouter();
  const [busy, setBusy] = useState<"same" | "new" | null>(null);
  const [error, setError] = useState("");

  async function go(kind: "same" | "new") {
    setBusy(kind);
    setError("");
    try {
      if (kind === "same") {
        const { runId } = await startRun(botId, questionSetId);
        router.push(`/runs/${runId}?base=${judgeRunId}`);
      } else {
        const { draftId } = await makeQuestions(botId);
        router.push(`/bots/${botId}/questions/${draftId}`);
      }
    } catch (e) {
      setError(errorText(e));
      setBusy(null);
    }
  }

  return (
    <div
      role="group"
      aria-label={`${last.botName} ${last.botVersion} 다시 검사`}
      className={styles.row}
    >
      {documentsChanged && <b>문서가 바뀌었어요. 새 질문으로 검사해 주세요</b>}
      <p role="status" className={ui.note}>
        {error}
      </p>
      <button
        type="button"
        className={documentsChanged ? ui.btn : ui.btnDark}
        onClick={() => go("same")}
        disabled={busy !== null}
      >
        {busy === "same" ? "시작하는 중…" : "같은 질문으로 다시 검사"}
      </button>
      {canMakeQuestions ? (
        <button
          type="button"
          className={documentsChanged ? ui.btnDark : ui.btn}
          onClick={() => go("new")}
          disabled={busy !== null}
        >
          {busy === "new" ? "시작하는 중…" : "새 질문으로 검사"}
        </button>
      ) : (
        <SoonButton message="문서로 질문 만들기는 준비 중이에요.">
          새 질문으로 검사 <small className={ui.soon}>준비 중</small>
        </SoonButton>
      )}
    </div>
  );
}
