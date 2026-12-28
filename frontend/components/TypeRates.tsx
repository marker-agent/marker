// 어떤 질문에서 틀렸나요? 질문 종류마다 "몇 개 중 고칠 답 몇 개". 많이 틀린 것부터.
import type { TypeRow } from "@/lib/api";
import { TYPE_NAMES } from "@/lib/labels";
import styles from "./TypeRates.module.css";

export default function TypeRates({ byType }: { byType: TypeRow[] }) {
  const rows = byType
    .map((row) => ({ ...row, fix: row.partial + row.wrong + row.missed }))
    .sort((a, b) => b.fix - a.fix);

  return (
    <section aria-labelledby="type-title" className={styles.card}>
      <h2 id="type-title" className={styles.title}>
        어떤 질문에서 틀렸나요?
      </h2>
      <ul className={styles.list}>
        {rows.map((row) => (
          <li key={row.type} className={row.fix > 0 ? styles.row : `${styles.row} ${styles.zero}`}>
            <span>{TYPE_NAMES[row.type]}</span>
            <b>
              {row.correct + row.fix}개 중 {row.fix}개
            </b>
          </li>
        ))}
      </ul>
    </section>
  );
}
