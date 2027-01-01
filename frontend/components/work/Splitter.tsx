"use client";
// 칸 사이를 끌어서 너비 바꾸기. 마우스로 끌거나, tab으로 고른 뒤 ← → 키를 눌러요.
import { useRef } from "react";
import styles from "./Splitter.module.css";

export default function Splitter({
  label,
  value,
  min,
  max,
  step,
  grow,
  onChange,
}: {
  label: string;
  value: number;
  min: number;
  max: number;
  step: number;
  /** 마우스를 오른쪽으로 1px 옮기면 값이 얼마나 커지는지 */
  grow: () => number;
  onChange: (value: number) => void;
}) {
  const from = useRef<{ x: number; value: number; grow: number } | null>(null);
  const set = (next: number) => onChange(Math.min(max, Math.max(min, next)));

  return (
    <div
      role="separator"
      tabIndex={0}
      aria-orientation="vertical"
      aria-label={label}
      aria-valuenow={Math.round(value)}
      aria-valuemin={min}
      aria-valuemax={max}
      className={styles.grip}
      onPointerDown={(event) => {
        event.currentTarget.setPointerCapture(event.pointerId);
        from.current = { x: event.clientX, value, grow: grow() };
      }}
      onPointerMove={(event) => {
        if (from.current)
          set(from.current.value + (event.clientX - from.current.x) * from.current.grow);
      }}
      onPointerUp={() => (from.current = null)}
      onPointerCancel={() => (from.current = null)}
      onKeyDown={(event) => {
        const way = { ArrowRight: 1, ArrowLeft: -1 }[event.key];
        if (!way) return;
        event.preventDefault();
        set(value + way * step * Math.sign(grow()));
      }}
    />
  );
}
