// 검사 상태와 "진행 보기 / 리포트 보기" 버튼. 내 봇과 검사 기록이 같이 써요.
import { PageLink } from "@/components/PageSwap";
import type { JudgeRun, RunStatus } from "@/lib/api";
import Working from "./Working";
import ui from "./ui.module.css";

export default function RunStatusLabel({ status, still }: { status: RunStatus; still?: boolean }) {
  if (status === "running") return <Working still={still}>검사 중</Working>;
  return { queued: "기다리는 중", done: "끝남", failed: "멈췄어요" }[status];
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
