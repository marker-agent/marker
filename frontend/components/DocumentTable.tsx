"use client";
// 문서 목록. 문서가 많으면 이름으로 찾고, 20개씩 이어서 봐요.
import type { DocumentRow, RunStatus } from "@/lib/api";
import { useFind, useMore } from "./LongList";
import ui from "./ui.module.css";
import styles from "./DocumentTable.module.css";

const STATUS: Record<RunStatus, string> = {
  queued: "기다리는 중",
  running: "읽는 중",
  done: "읽음",
  failed: "글자를 못 읽었어요",
};

export default function DocumentTable({ documents }: { documents: DocumentRow[] }) {
  const { find, has, text } = useFind("문서 이름", documents.length);
  const rows = documents.filter((doc) => has(doc.filename));
  const { visible, more } = useMore(rows, 20, text);

  return (
    <section aria-label="문서 목록" className={ui.tableCard}>
      {find && <div className={ui.tableTop}>{find}</div>}
      <div className={ui.scroll}>
        <table className={ui.table}>
          <thead>
            <tr>
              <th scope="col">문서</th>
              <th scope="col">쪽 수</th>
              <th scope="col">상태</th>
            </tr>
          </thead>
          <tbody>
            {visible.map((doc) => (
              <tr key={doc.documentId}>
                <td>
                  <b className={styles.name}>{doc.filename}</b>
                </td>
                <td className={ui.nowrap}>
                  {doc.pages === null ? "–" : `${doc.pages.toLocaleString("ko-KR")}쪽`}
                </td>
                <td>{doc.status === "failed" ? <b>{STATUS.failed}</b> : STATUS[doc.status]}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {rows.length === 0 && (
        <p className={ui.empty}>
          {text ? "찾는 이름의 문서가 없어요." : "아직 올린 문서가 없어요."}
        </p>
      )}
      {more}
    </section>
  );
}
