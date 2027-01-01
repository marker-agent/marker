// 검사 상태와 "진행 보기 / 리포트 보기" 버튼. 실시간 테스트, 검사 기록, 내 봇이 나눠 써요.
import { PageLink } from "@/components/PageSwap";
import type { JudgeRun, RunStatus } from "@/lib/api";
import Working from "./Working";
import ui from "./ui.module.css";

export default function RunStatusLabel({ status }: { status: RunStatus }) {
  if (status === "running") return <Working>검사 중</Working>;
  return { queued: "기다리는 중", done: "끝남", failed: "멈췄어요", stopped: "멈췄어요" }[status];
}

export function RunLink({ run }: { run: JudgeRun }) {
  const [href, label] =
    run.status === "done"
      ? [`/reports/${run.judgeRunId}`, "리포트 보기 →"]
      : [`/runs/${run.runId}`, "진행 보기 →"];
  return (
    <PageLink
      href={href}
      className={ui.goMain}
      aria-label={`${run.botName} ${run.botVersion} ${label}`}
    >
      {label}
    </PageLink>
  );
}
