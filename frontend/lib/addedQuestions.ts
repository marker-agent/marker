"use client";
// 직접 추가한 질문. 서버에 "질문 하나 추가"가 아직 없어서 이 브라우저 탭에만 잠깐 담아 둬요.
// 시험지 화면과 직접 물어보기 화면이 같이 써요. 탭을 닫으면 사라져요.
import { useEffect, useState } from "react";
import type { QuestionType } from "@/lib/api";

export type AddedQuestion = {
  text: string;
  expected: string;
  type: QuestionType | null; // 종류를 안 골랐으면 null
  source: string;
};

const KEY = "mk-added";

export function useAddedQuestions() {
  const [added, setAdded] = useState<AddedQuestion[]>([]);

  // 서버가 그린 화면과 달라지지 않게, 화면이 뜬 다음에 읽어요
  useEffect(() => {
    try {
      setAdded(JSON.parse(sessionStorage.getItem(KEY) ?? "[]"));
    } catch {
      // 저장이 막힌 브라우저에서는 빈 목록으로 시작해요
    }
  }, []);

  function add(question: AddedQuestion) {
    const next = [...added, question];
    setAdded(next);
    try {
      sessionStorage.setItem(KEY, JSON.stringify(next));
    } catch {
      // 저장이 막혀도 이 화면에서는 계속 보여요
    }
  }

  return { added, add };
}
