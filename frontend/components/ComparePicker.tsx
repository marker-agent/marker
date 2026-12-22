"use client";
// 비교할 두 검사 고르기. 고르면 주소가 바뀌어서 링크로 나눌 수 있어요.
import { useRouter } from "next/navigation";
import ui from "./ui.module.css";
import styles from "./ComparePicker.module.css";

type Props = { options: { id: number; label: string }[]; base: number; target: number };

export default function ComparePicker({ options, base, target }: Props) {
  const router = useRouter();
  const go = (next: { base: number; target: number }) =>
    router.push(`/compare?base=${next.base}&target=${next.target}`);

  return (
    <div className={styles.row}>
      <label className={ui.field}>
        지난 버전
        <select
          className={ui.input}
          value={base}
          onChange={(event) => go({ base: Number(event.target.value), target })}
        >
          {options.map((o) => (
            <option key={o.id} value={o.id} disabled={o.id === target}>
              {o.label}
            </option>
          ))}
        </select>
      </label>
      <label className={ui.field}>
        이번 버전
        <select
          className={ui.input}
          value={target}
          onChange={(event) => go({ base, target: Number(event.target.value) })}
        >
          {options.map((o) => (
            <option key={o.id} value={o.id} disabled={o.id === base}>
              {o.label}
            </option>
          ))}
        </select>
      </label>
    </div>
  );
}
