"use client";
// 시험지 화면의 "이 시험지로 검사": 봇을 고르고 누르면 검사를 시작하고 진행 화면으로 가요
import { useState } from "react";
import { useRouter } from "next/navigation";
import { startRun, type Bot } from "@/lib/api";
import { errorText } from "@/lib/errorText";
import ui from "./ui.module.css";
import styles from "./StartRun.module.css";

type Props = { bots: Bot[]; firstBotId: number; questionSetId: number };

export default function StartRun({ bots, firstBotId, questionSetId }: Props) {
  const router = useRouter();
  const [botId, setBotId] = useState(firstBotId);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function start() {
    setBusy(true);
    setError("");
    try {
      const { runId } = await startRun(botId, questionSetId);
      router.push(`/runs/${runId}`);
    } catch (e) {
      setError(errorText(e));
      setBusy(false);
    }
  }

  return (
    <div className={styles.box}>
      <div className={styles.row}>
        <select
          className={ui.input}
          aria-label="검사할 봇"
          value={botId}
          onChange={(event) => setBotId(Number(event.target.value))}
        >
          {bots.map((bot) => (
            <option key={bot.botId} value={bot.botId}>
              {bot.name} {bot.version}
            </option>
          ))}
        </select>
        <button type="button" className={ui.btnPoint} onClick={start} disabled={busy}>
          {busy ? "시작하는 중…" : "이 시험지로 검사 →"}
        </button>
      </div>
      <p role="status" className={ui.note}>
        {error}
      </p>
    </div>
  );
}
