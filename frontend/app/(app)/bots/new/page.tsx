// A-1. 봇 등록 (주소 /bots/new). 시험지 목록 API가 아직 없어서, 고를 시험지는 검사 기록에서 뽑아요.
import Link from "next/link";
import { getJudgeRuns } from "@/lib/api";
import { usedExams } from "@/lib/runs";
import NewBotForm from "@/components/NewBotForm";
import ui from "@/components/ui.module.css";

export const metadata = { title: "봇 등록 · MARKER" };

export default async function NewBotPage() {
  const exams = usedExams(await getJudgeRuns());

  return (
    <>
      <header>
        <Link href="/bots">← 내 봇으로</Link>
        <h1 className={ui.title}>봇 등록</h1>
      </header>
      <NewBotForm exams={exams} />
    </>
  );
}
