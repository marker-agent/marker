"use client";
// 비슷하게 틀린 답을 묶어 보여 줘요. 번호를 누르면 그 질문으로 가요.
import { useState } from "react";
import type { CauseGroup } from "@/lib/api";
import Icon from "./Icon";
import styles from "./CauseGroups.module.css";

export default function CauseGroups({
  groups,
  onPick,
}: {
  groups: CauseGroup[];
  onPick: (number: number) => void;
}) {
  const [open, setOpen] = useState(true);
  return (
    <section className={styles.box}>
      <h2>
        <button type="button" aria-expanded={open} onClick={() => setOpen(!open)}>
          <span>
            오류 원인 분석 <small>추정</small>
          </span>
          <Icon name="open" size={13} />
        </button>
      </h2>
      {open && (
        <ul>
          {groups.map((group) => (
            <li key={group.name}>
              <div>
                <b>
                  {group.name} {group.numbers.length}개
                </b>{" "}
                {group.note && <small>{group.note}</small>}
                <p>{group.text}</p>
                {group.followup && (
                  <p>
                    <small>후속 질문 결과</small> {group.followup}
                  </p>
                )}
              </div>
              <div className={styles.numbers}>
                {group.numbers.map((n) => (
                  <button key={n} type="button" onClick={() => onPick(n)}>
                    #{String(n).padStart(2, "0")}
                  </button>
                ))}
              </div>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
