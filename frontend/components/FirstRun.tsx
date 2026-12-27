"use client";
// 등록만 하고 아직 검사 안 한 봇의 "검사하기": 문서로 질문 만들기 · 쓰던 시험지 · 새 시험지 파일 중에 골라요.
import { useRef } from "react";
import { useRouter } from "next/navigation";
import {
  canMakeQuestions,
  makeQuestions,
  startRun,
  uploadQuestionSet,
  type Bot,
  type QuestionSet,
} from "@/lib/api";
import QuestionPicker from "./QuestionPicker";
import ui from "./ui.module.css";
import styles from "./QuestionPicker.module.css";

type Props = { bot: Bot; exams: Pick<QuestionSet, "questionSetId" | "name">[] };

export default function FirstRun({ bot: { botId, name, version }, exams }: Props) {
  const router = useRouter();
  // 이미 올린 시험지. 검사 시작만 실패했을 때 다시 눌러도 또 올리지 않아요
  const uploaded = useRef<{ file: File; name: string; questionSetId: number } | null>(null);

  async function begin(questionSetId: number) {
    const { runId } = await startRun(botId, questionSetId);
    router.push(`/runs/${runId}`);
  }

  async function upload(data: FormData) {
    const file = data.get("examFile") as File;
    const examName = String(data.get("examName")).trim() || file.name.replace(/\.[^.]+$/, "");
    if (uploaded.current?.file !== file || uploaded.current.name !== examName) {
      const { questionSetId } = await uploadQuestionSet(examName, file);
      uploaded.current = { file, name: examName, questionSetId };
    }
    await begin(uploaded.current.questionSetId);
  }

  return (
    <QuestionPicker
      button="검사하기"
      label={`${name} ${version} 검사하기`}
      title="어떤 질문으로 검사할까요?"
      about={`${name} ${version}`}
      choices={[
        {
          name: "문서로 질문 만들기",
          text: "MARKER가 문서를 보고 질문을 만들어요. 질문을 확인한 뒤 시작해요.",
          best: canMakeQuestions,
          soon: !canMakeQuestions,
          start: async () => {
            const { draftId } = await makeQuestions(botId);
            router.push(`/bots/${botId}/questions/${draftId}`);
          },
        },
        ...exams.map((exam) => ({
          name: exam.name,
          text: "전에 쓴 이 시험지의 질문을 그대로 물어봐요.",
          start: () => begin(exam.questionSetId),
        })),
      ]}
      more={(run, busy) => (
        <details className={styles.upload}>
          <summary>내 시험지 파일 올리기</summary>
          <form
            onSubmit={(event) => {
              event.preventDefault();
              const data = new FormData(event.currentTarget);
              run(() => upload(data));
            }}
          >
            <label className={ui.field}>
              <span>
                시험지 파일 <small>한 줄에 질문 하나인 JSONL</small>
              </span>
              <input className={ui.input} name="examFile" type="file" accept=".jsonl" required />
            </label>
            <label className={ui.field}>
              <span>
                시험지 이름 <small>비우면 파일 이름</small>
              </span>
              <input className={ui.input} name="examName" maxLength={100} />
            </label>
            <button type="submit" className={ui.btn} disabled={busy}>
              이 파일로 검사
            </button>
          </form>
        </details>
      )}
    />
  );
}
