"use client";
// 시험지 화면의 "+ 시험지 추가". 추가하면 그 시험지를 바로 열어요.
import { useRouter } from "next/navigation";
import { useExams } from "@/lib/addedExams";
import NewExam from "./NewExam";

export default function ExamAdd() {
  const router = useRouter();
  const { add } = useExams([]);
  return (
    <NewExam
      onAdded={(exam) => {
        add(exam);
        router.push(`/exam?set=${exam.questionSetId}`);
      }}
    />
  );
}
