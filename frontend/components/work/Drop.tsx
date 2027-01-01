"use client";
// 단추를 누르면 아래로 펴지는 목록. 바깥을 누르거나 Esc를 누르면 닫혀요.
import { useEffect, useRef, useState } from "react";
import styles from "./Drop.module.css";

export default function Drop({
  label,
  value,
  className,
  button,
  disabled,
  children,
}: {
  label: string;
  /** 지금 고른 것. 화면 읽기 프로그램에 같이 읽어 줘요 */
  value?: string;
  className: string;
  button: React.ReactNode;
  disabled?: boolean;
  /** close를 부르면 닫혀요 */
  children: (close: () => void) => React.ReactNode;
}) {
  const box = useRef<HTMLDivElement>(null);
  const [open, setOpen] = useState(false);

  useEffect(() => {
    if (!open) return;
    const onDown = (event: PointerEvent) =>
      !box.current.contains(event.target as Node) && setOpen(false);
    const onKey = (event: KeyboardEvent) => {
      if (event.key !== "Escape") return;
      setOpen(false);
      box.current.querySelector("button").focus();
    };
    document.addEventListener("pointerdown", onDown);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("pointerdown", onDown);
      document.removeEventListener("keydown", onKey);
    };
  }, [open]);

  /** 고르면 그 줄이 사라져서, 누르던 단추로 돌아가요. 안 그러면 키보드로 쓰는 사람이 자리를 잃어요 */
  function close() {
    setOpen(false);
    box.current.querySelector("button").focus();
  }

  return (
    <div ref={box} className={styles.box}>
      <button
        type="button"
        className={className}
        aria-label={value ? `${label}: ${value}` : label}
        title={label}
        aria-expanded={open}
        disabled={disabled}
        onClick={() => setOpen(!open)}
      >
        {button}
      </button>
      {open && (
        <div role="group" aria-label={label} className={styles.list}>
          {children(close)}
        </div>
      )}
    </div>
  );
}
