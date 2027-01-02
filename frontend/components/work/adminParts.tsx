// 관리자 화면의 탭들이 같이 쓰는 이름 · 계산 · 제목 줄
import type { Admin, AdminRun, RunStatus } from "@/lib/api";
import styles from "./AdminView.module.css";

export const TABS = {
  home: "개요",
  runs: "평가",
  accuracy: "정확도 · 신고",
  cost: "비용",
  users: "사용자",
};
export type Tab = keyof typeof TABS;
type Go = (to: { tab: Tab; run?: number; user?: string; status?: RunStatus }) => void;

export const STATUS: Record<RunStatus, string> = {
  failed: "실패",
  running: "진행 중",
  queued: "대기",
  done: "완료",
  stopped: "멈춤",
};
export const VERDICTS = ["정답", "부분", "오답", "확인 필요"];

export const money = (usd: number | null, digits = 2) =>
  usd === null ? "–" : `$${usd.toFixed(digits)}`;
export const sum = (list: number[]) => list.reduce((a, b) => a + b, 0);
export const costOf = (runs: AdminRun[]) => sum(runs.map((run) => run.costUsd ?? 0));
export const on = (runs: AdminRun[], day: string) =>
  runs.filter((run) => run.startedAt.startsWith(day));
export const share = (part: number, whole: number) => `${((part / whole) * 100 || 0).toFixed(1)}%`;

export function go({ tab, run, user, status }: Parameters<Go>[0]) {
  const url = new URL(window.location.href);
  url.search = new URLSearchParams({
    tab,
    ...(run && { run: String(run) }),
    ...(user && { user }),
    ...(status && { status }),
  }).toString();
  window.history.pushState(null, "", url);
}

export const falseRate = (admin: Admin, version: string) => {
  const cases = admin.runs.filter((r) => r.markerVersion === version).flatMap((r) => r.cases);
  const reports = admin.reports.filter((r) => r.markerVersion === version).length;
  const review = cases.filter((c) => c.verdict === "확인 필요").length;
  return { total: cases.length, reports, review };
};

/** 제목 줄 + 내용. 오른쪽에 링크나 고르는 칸을 둘 수 있어요 */
export function Part({
  title,
  note,
  side,
  children,
}: {
  title: string;
  note?: string;
  side?: React.ReactNode;
  children: React.ReactNode;
}) {
  return (
    <section className={styles.part}>
      <div className={styles.head}>
        <h2>
          {title} {note && <small>{note}</small>}
        </h2>
        {side}
      </div>
      {children}
    </section>
  );
}

export function More({ label, onClick }: { label: string; onClick: () => void }) {
  return (
    <button type="button" className={styles.more} onClick={onClick}>
      {label} →
    </button>
  );
}
