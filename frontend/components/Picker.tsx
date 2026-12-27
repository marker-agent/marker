"use client";
// 고르는 칸: 누르면 목록이 펼쳐지고, 많으면 그 안에서 찾아요. 고른 것은 형광펜으로 칠해요.
import { useEffect, useId, useRef, useState } from "react";
import { matches } from "./LongList";
import ui from "./ui.module.css";
import styles from "./Picker.module.css";

export type Option = { id: string | number; name: string; note?: string; disabled?: boolean };

type Props = {
  what: string; // "봇"처럼 무엇을 고르는지
  options: Option[];
  value: string | number | null;
  empty?: string; // 아무것도 안 골랐을 때 보이는 말
  onPick: (id: string | number) => void;
  noFind?: boolean; // 옆에 찾기 칸이 따로 있을 때
  className?: string;
};

export default function Picker({
  what,
  options,
  value,
  empty = "골라 주세요",
  onPick,
  noFind,
  className,
}: Props) {
  const box = useRef<HTMLDivElement>(null);
  const listId = useId();
  const [open, setOpen] = useState(false);
  const picked = options.find((option) => option.id === value);

  useEffect(() => {
    if (!open) return;
    const outside = (event: PointerEvent) =>
      !box.current?.contains(event.target as Node) && setOpen(false);
    document.addEventListener("pointerdown", outside);
    return () => document.removeEventListener("pointerdown", outside);
  }, [open]);

  function close() {
    setOpen(false);
    box.current.querySelector("button").focus();
  }

  /** 위아래 키로 옮기고 Esc로 닫아요 */
  function onKeyDown(event: React.KeyboardEvent) {
    if (!open) return;
    if (event.key === "Escape") {
      event.preventDefault();
      close();
    }
    if (event.key !== "ArrowDown" && event.key !== "ArrowUp") return;
    event.preventDefault();
    const rows = [...box.current.querySelectorAll<HTMLElement>("li button:enabled")];
    const at = rows.indexOf(document.activeElement as HTMLElement);
    rows[
      Math.min(Math.max(0, at + (event.key === "ArrowDown" ? 1 : -1)), rows.length - 1)
    ]?.focus();
  }

  return (
    <div
      ref={box}
      className={`${styles.box} ${className ?? ""}`}
      onKeyDown={onKeyDown}
      onBlur={(event) => {
        const next = event.relatedTarget as Node | null;
        if (next && !box.current.contains(next)) setOpen(false);
      }}
    >
      <button
        type="button"
        className={`${ui.input} ${styles.button}`}
        aria-label={`${what} 고르기: ${picked?.name ?? empty}`}
        aria-expanded={open}
        aria-controls={listId}
        title={picked?.name}
        onClick={() => setOpen(!open)}
      >
        {picked?.name ?? empty}
      </button>
      {open && (
        <Options
          id={listId}
          what={what}
          options={options}
          value={value}
          noFind={noFind}
          onPick={(id) => {
            close();
            if (id !== value) onPick(id);
          }}
        />
      )}
    </div>
  );
}

function Options({
  id,
  what,
  options,
  value,
  onPick,
  noFind,
}: Omit<Props, "empty" | "className"> & { id: string }) {
  const list = useRef<HTMLUListElement>(null);
  const [text, setText] = useState("");
  const found = options.filter((option) => matches(text, option.name));

  // 펼치면 고른 것이 보이게 하고, 찾기 칸이나 고른 것부터 시작해요
  useEffect(() => {
    const now = list.current.querySelector<HTMLElement>("[aria-current]");
    if (now) list.current.scrollTop = now.offsetTop - list.current.clientHeight / 2;
    const first = list.current.parentElement.querySelector("input") ?? now;
    first?.focus({ preventScroll: true });
  }, []);

  return (
    <div id={id} className={styles.open}>
      {options.length > 8 && !noFind && (
        <input
          type="search"
          className={ui.input}
          placeholder="이름으로 찾기"
          aria-label={`${what} 이름으로 찾기`}
          value={text}
          onChange={(event) => setText(event.target.value)}
        />
      )}
      <ul ref={list} aria-label={`${what} 목록`}>
        {found.map((option) => (
          <li key={option.id}>
            <button
              type="button"
              aria-current={option.id === value ? "true" : undefined}
              disabled={option.disabled}
              onClick={() => onPick(option.id)}
            >
              <span>
                <mark>{option.name}</mark>
              </span>
              {option.note && <small>{option.note}</small>}
            </button>
          </li>
        ))}
        {found.length === 0 && <li className={styles.none}>찾는 이름이 없어요.</li>}
      </ul>
    </div>
  );
}
