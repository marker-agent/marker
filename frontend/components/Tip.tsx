"use client";
// 제목 옆 네모 "?". 누르면 아래에 짧은 설명이 펼쳐져요.
import { useId, useState } from "react";
import styles from "./Tip.module.css";

export default function Tip({ about, children }: { about: string; children: React.ReactNode }) {
  const [open, setOpen] = useState(false);
  const id = useId();
  return (
    <>
      <button
        type="button"
        className={styles.button}
        aria-label={`${about} 설명`}
        aria-expanded={open}
        aria-controls={id}
        onClick={() => setOpen(!open)}
      >
        ?
      </button>
      <span id={id} role="status" className={styles.text}>
        {open && children}
      </span>
    </>
  );
}
