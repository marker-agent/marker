"use client";
// 고칠 점: 틀린 답을 종류로 묶어 "어떻게 고치면 되는지"를 먼저 보여 줘요. 많은 것부터.
// 버튼을 누르면 아래 표가 그 답만 보여 줘요 (주소 ?show=… 를 TurnTable이 읽어요).
import type { ReportTurn } from "@/lib/api";
import { FIXES, type FixKey } from "@/lib/labels";
import { LIST_ID, showTurns } from "./TurnTable";
import ui from "./ui.module.css";
import styles from "./FixList.module.css";

export default function FixList({ turns }: { turns: ReportTurn[] }) {
  const groups = (Object.keys(FIXES) as FixKey[])
    .map((key) => ({ key, ...FIXES[key], count: turns.filter((t) => t.verdict === key).length }))
    .filter((group) => group.count > 0)
    .sort((a, b) => b.count - a.count);

  function open(key: FixKey) {
    showTurns(key);
    const calm = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    document.getElementById(LIST_ID)?.scrollIntoView({ behavior: calm ? "auto" : "smooth" });
  }

  return (
    <section aria-labelledby="fix-title" className={styles.card}>
      <h2 id="fix-title" className={styles.title}>
        고칠 점
      </h2>
      {groups.length === 0 ? (
        <p className={styles.desc}>고칠 답이 없어요.</p>
      ) : (
        <p className={styles.desc}>많이 틀린 것부터예요. 하나씩 고치고 다시 검사해 보세요.</p>
      )}
      <ul className={styles.list}>
        {groups.map((group) => (
          <li key={group.key} className={styles.row}>
            <span className={styles.count}>
              {group.count}
              <small>개</small>
            </span>
            <div>
              <b>{group.advice}</b>
              <p className={styles.name}>{group.name}</p>
            </div>
            <button
              type="button"
              className={ui.btn}
              aria-label={`이 답 보기 ↓ ${group.name} ${group.count}개`}
              onClick={() => open(group.key)}
            >
              이 답 보기 ↓
            </button>
          </li>
        ))}
      </ul>
    </section>
  );
}
