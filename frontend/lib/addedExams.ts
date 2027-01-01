"use client";
// 이 탭에서 올린 시험지. 서버에 시험지 목록이 아직 없어서, 한 번 검사하기 전까지는 여기서 기억해요.
// 시험지 화면과 새 검사가 같이 써요.
import { useEffect, useState } from "react";
import type { Exam } from "./runs";

const KEY = "mk-exams";

/** 올린 시험지와 검사에 쓴 시험지(used)를 합친 목록. 방금 올린 것이 맨 위예요 */
export function useExams(used: Exam[]) {
  const [added, setAdded] = useState<Exam[]>([]);

  // 서버가 그린 화면과 달라지지 않게, 화면이 뜬 다음에 읽어요
  useEffect(() => {
    try {
      setAdded(JSON.parse(sessionStorage.getItem(KEY) ?? "[]"));
    } catch {
      // 저장이 막힌 브라우저에서는 빈 목록으로 시작해요
    }
  }, []);

  function add(exam: Exam) {
    // 파일 두 개를 한꺼번에 넣으면 이어서 두 번 불려요. 그때의 목록에 더해야 앞의 것이 안 지워져요
    setAdded((old) => {
      const next = [exam, ...old.filter((e) => e.questionSetId !== exam.questionSetId)];
      try {
        sessionStorage.setItem(KEY, JSON.stringify(next));
      } catch {
        // 저장이 막혀도 이 화면에서는 계속 보여요
      }
      return next;
    });
  }

  const fresh = added.filter((e) => !used.some((u) => u.questionSetId === e.questionSetId));
  return { exams: [...fresh, ...used], added, add };
}
