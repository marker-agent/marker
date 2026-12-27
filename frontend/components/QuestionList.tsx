"use client";
// 시험지 질문 표. 종류로 거르면 주소(?type=…)가 바뀌고, 직접 추가한 질문은 맨 위에 보여요.
import { useRouter, useSearchParams } from "next/navigation";
import type { Question, QuestionType } from "@/lib/api";
import type { Exam } from "@/lib/runs";
import { useAddedQuestions } from "@/lib/addedQuestions";
import { TYPE_NAMES } from "@/lib/labels";
import { useFind, useMore } from "./LongList";
import NewQuestion from "./NewQuestion";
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
  exams,
  questions,
}: {
  examId?: number; // 지금 보는 시험지
  exams: Exam[];
  questions: Question[];
}) {
  const { added, add } = useAddedQuestions(examId);
  const router = useRouter();
  const name = exams.find((exam) => exam.questionSetId === examId)?.name;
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

  const { find, has, text } = useFind("질문", rows.length);
  const found = rows.filter((row) => (!picked || row.type === picked) && has(row.text, row.id));
  const { visible, more } = useMore(found, 30, `${picked} ${text}`);

  function show(type: QuestionType | null) {
    const url = new URL(window.location.href);
    if (type) url.searchParams.set("type", type);
    else url.searchParams.delete("type");
    window.history.pushState(null, "", url);
  }

  return (
    <>
      <div className={styles.sum}>
        {exams.length > 1 ? (
          <div className={styles.exam}>
            <select
              className={ui.input}
              aria-label="시험지 고르기"
              value={name ? examId : ""}
              onChange={(event) => router.push(`/exam?set=${event.target.value}`)}
            >
              {!name && <option value="">방금 만든 시험지</option>}
              {exams.map((exam) => (
                <option key={exam.questionSetId} value={exam.questionSetId}>
                  {exam.name}
                </option>
              ))}
            </select>
          </div>
        ) : (
          name && <div>{name}</div>
        )}
        <div>
          질문 <b className={styles.total}>{rows.length}</b>
        </div>
        {types.map((type) => (
          <div key={type}>
            <small>{TYPE_NAMES[type]}</small> <b>{count(type)}</b>
          </div>
        ))}
        {added.length > 0 && (
          <div>
            <small>직접 추가</small> <b>{added.length}</b>
          </div>
        )}
        <PageLink
          href={examId ? `/check?set=${examId}` : "/check"}
          className={`${ui.go} ${styles.check}`}
        >
          검사하기 →
        </PageLink>
      </div>

      <section aria-label="질문 목록" className={ui.tableCard}>
        <div className={ui.tableTop}>
          <div role="group" aria-label="종류로 거르기" className={ui.filters}>
            <button type="button" aria-pressed={!picked} onClick={() => show(null)}>
              전체
            </button>
            {types.map((type) => (
              <button
                key={type}
                type="button"
                aria-pressed={picked === type}
                onClick={() => show(type)}
              >
                {TYPE_NAMES[type]}
              </button>
            ))}
          </div>
          <NewQuestion
            onAdd={(question) => {
              add(question);
              if (picked) show(null); // 걸러 보던 중이어도 새 질문이 보이게
            }}
          />
        </div>

        {find && <div className={ui.tableTop}>{find}</div>}
        {added.length > 0 && (
          <p className={styles.notice}>
            직접 추가한 질문은 아직 저장되지 않아서 검사에는 안 들어가요. 이 탭을 닫으면 사라져요.
          </p>
        )}

        <div className={ui.scroll}>
          <table className={`${ui.table} ${styles.table}`}>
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
        {more}
      </section>
    </>
  );
}
