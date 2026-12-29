"use client";
// 시험지 질문 표. 종류로 거르면 주소(?type=…)가 바뀌고, 직접 추가한 질문은 맨 위에 보여요.
import { useEffect, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { getQuestions, type Question, type QuestionType } from "@/lib/api";
import { useExams } from "@/lib/addedExams";
import type { Exam } from "@/lib/runs";
import { useAddedQuestions } from "@/lib/addedQuestions";
import { TYPE_NAMES } from "@/lib/labels";
import { setQuery, useFind, usePages } from "./LongList";
import NewQuestion from "./NewQuestion";
import Picker from "./Picker";
import { PageLink } from "./PageSwap";
import ui from "./ui.module.css";
import styles from "./QuestionList.module.css";

const ALL_TYPES = Object.keys(TYPE_NAMES) as QuestionType[];

function goldLabel(q: Question): string {
  if (q.goldSource) return `${q.goldSource} ${q.goldPages?.join(", ") ?? "?"}쪽`;
  return q.type === "trap" ? "문서에 없음" : "몇 쪽인지 몰라요";
}

export default function QuestionList({
  examId,
  exams: used,
  questions: given,
}: {
  examId?: number; // 지금 보는 시험지
  exams: Exam[];
  questions: Question[];
}) {
  const { added, add } = useAddedQuestions(examId);
  const { exams, added: uploaded } = useExams(used);
  const router = useRouter();

  // 예시 화면에서 올린 시험지는 이 브라우저에만 있어서, 서버가 못 준 질문을 여기서 읽어요
  const [own, setOwn] = useState<Question[]>([]);
  const isOwn = given.length === 0 && uploaded.some((exam) => exam.questionSetId === examId);
  useEffect(() => {
    if (isOwn) getQuestions(examId).then(setOwn, () => {});
  }, [isOwn, examId]);
  const questions = isOwn ? own : given;
  const param = useSearchParams().get("type");

  const rows = [
    // 직접 추가한 질문은 맨 위에, 방금 넣은 것부터
    ...added
      .map((q, i) => ({ ...q, expectedAnswer: q.expected, mine: true, id: `추가 ${i + 1}` }))
      .reverse(),
    ...questions.map((q) => ({ ...q, source: goldLabel(q), mine: false, id: q.questionId })),
  ];
  const count = (type: QuestionType) => rows.filter((row) => row.type === type).length;
  const types = ALL_TYPES.filter((type) => count(type) > 0); // 이 시험지에 있는 종류만
  const picked = types.find((type) => type === param) ?? null;

  const { find, has } = useFind("질문", rows.length);
  const found = rows.filter((row) => (!picked || row.type === picked) && has(row.text, row.id));
  const { visible, pager } = usePages(found, 20);

  const show = (type: QuestionType | null) => setQuery({ type });

  return (
    <section aria-label="질문 목록" className={ui.tableCard}>
      <div className={ui.bar}>
        <Picker
          what="시험지"
          className={ui.pick}
          options={exams.map((exam) => ({
            id: exam.questionSetId,
            name: exam.name,
            note: `질문 ${exam.total}개`,
          }))}
          value={examId ?? null}
          empty={examId ? "방금 만든 시험지" : "아직 시험지가 없어요"}
          onPick={(id) => router.push(`/exam?set=${id}`)}
        />
        <div className={ui.barEnd}>
          <PageLink href={examId ? `/check?set=${examId}` : "/check"} className={ui.goMain}>
            검사하기 →
          </PageLink>
        </div>
      </div>
      <div className={ui.bar}>
        <div role="group" aria-label="종류로 거르기" className={ui.filters}>
          <button type="button" aria-pressed={!picked} onClick={() => show(null)}>
            전체 {rows.length}
          </button>
          {types.map((type) => (
            <button
              key={type}
              type="button"
              aria-pressed={picked === type}
              onClick={() => show(type)}
            >
              {TYPE_NAMES[type]} {count(type)}
            </button>
          ))}
        </div>
        <div className={ui.barEnd}>
          {find}
          <NewQuestion
            onAdd={(question) => {
              add(question);
              show(null); // 거르거나 뒤쪽을 보던 중이어도 새 질문이 보이게
            }}
          />
        </div>
      </div>

      {added.length > 0 && (
        <p className={styles.notice}>
          직접 추가한 질문 {added.length}개는 아직 저장되지 않아서 검사에는 안 들어가요. 이 탭을
          닫으면 사라져요.
        </p>
      )}

      <div className={ui.scroll}>
        <table className={`${ui.table} ${ui.stack} ${styles.table}`}>
          <thead>
            <tr>
              <th scope="col">번호</th>
              <th scope="col">질문</th>
              <th scope="col">종류</th>
              <th scope="col">답이 적힌 곳</th>
            </tr>
          </thead>
          <tbody>
            {visible.map((row) => (
              <tr key={row.id}>
                <td className={styles.id}>{row.id}</td>
                <td>
                  {row.text}
                  {row.mine && row.expectedAnswer && (
                    <span className={ui.sub}>정답: {row.expectedAnswer}</span>
                  )}
                </td>
                <td className={ui.nowrap}>{row.type ? TYPE_NAMES[row.type] : "–"}</td>
                <td>{row.source}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {found.length === 0 && <p className={ui.empty}>찾는 질문이 없어요.</p>}
      {pager}
    </section>
  );
}
