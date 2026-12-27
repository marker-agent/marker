"use client";
// 문서 목록. 문서가 많으면 이름으로 찾고, 20개씩 이어서 봐요.
import { useSearchParams } from "next/navigation";
import type { DocumentRow, RunStatus } from "@/lib/api";
import { setQuery, useFind, usePages } from "./LongList";
import ui from "./ui.module.css";
import styles from "./DocumentTable.module.css";

const STATUS: Record<RunStatus, string> = {
  queued: "기다리는 중",
  running: "읽는 중",
  done: "읽음",
  failed: "글자를 못 읽었어요",
};

const FILTERS: { key: string | null; label: string; test: (doc: DocumentRow) => boolean }[] = [
  { key: null, label: "전체", test: () => true },
  { key: "done", label: "읽음", test: (doc) => doc.status === "done" },
  {
    key: "reading",
    label: "읽는 중",
    test: (doc) => doc.status === "queued" || doc.status === "running",
  },
  { key: "failed", label: "못 읽음", test: (doc) => doc.status === "failed" },
];

export default function DocumentTable({ documents }: { documents: DocumentRow[] }) {
  const { find, has } = useFind("문서 이름", documents.length);
  const show = useSearchParams().get("show");
  const filters = FILTERS.map((f) => ({ ...f, count: documents.filter(f.test).length }));
  const filter = filters.find((f) => f.key === show) ?? filters[0];
  const rows = documents.filter((doc) => filter.test(doc) && has(doc.filename));
  const { visible, pager, top } = usePages(rows, 20);

  return (
    <section ref={top} aria-label="문서 목록" className={ui.tableCard}>
      <div className={ui.bar}>
        <div role="group" aria-label="상태로 거르기" className={ui.filters}>
          {filters
            .filter((f) => f.count > 0 || f.key === null)
            .map((f) => (
              <button
                key={f.label}
                type="button"
                aria-pressed={f === filter}
                onClick={() => setQuery({ show: f.key })}
              >
                {f.label} {f.count}
              </button>
            ))}
        </div>
        {find && <div className={ui.barEnd}>{find}</div>}
      </div>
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
          {documents.length > 0 ? "찾는 문서가 없어요." : "아직 올린 문서가 없어요."}
        </p>
      )}
      {pager}
    </section>
  );
}
