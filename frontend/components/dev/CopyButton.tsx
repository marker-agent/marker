"use client";
// 명령 복사 버튼. 복사가 막힌 브라우저에서는 직접 고르라고 알려 줘요.
import { useState } from "react";
import styles from "./dev.module.css";

export default function CopyButton({ text, label }: { text: string; label: string }) {
  const [state, setState] = useState("");

  async function copy() {
    try {
      await navigator.clipboard.writeText(text);
      setState("복사됨");
    } catch {
      setState("직접 선택해 주세요");
    }
    setTimeout(() => setState(""), 1500);
  }

  return (
    <button type="button" className={styles.copy} onClick={copy} aria-label={`${label} 복사`}>
      <span aria-live="polite">{state || "복사"}</span>
    </button>
  );
}
