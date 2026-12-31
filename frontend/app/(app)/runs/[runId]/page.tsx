// B. 실시간 테스트 (주소 /runs/3): 질문이 하나씩 채점되는 모습
// "같은 질문으로 다시 검사"로 왔으면(?base=지난 채점 번호) 끝난 뒤 비교 화면으로 넘어가요.
// 남은 시간은 서버에 아직 없어서 보여 주지 않아요 (docs/api.md "진행 상태").
import PageHead from "@/components/PageHead";
import { PageLink } from "@/components/PageSwap";
import { getJudgeRuns, getRun, getRunTurns, type Grade, type RunTurn } from "@/lib/api";
import { TYPE_NAMES } from "@/lib/labels";
import { orNotFound } from "@/lib/orNotFound";
import { percent } from "@/lib/runs";
import AutoRefresh from "@/components/AutoRefresh";
import GoTo from "@/components/GoTo";
import GradeChip from "@/components/GradeChip";
import RestartExample from "@/components/RestartExample";
import RunStatusLabel from "@/components/RunStatus";
import StopRun from "@/components/StopRun";
import Working from "@/components/Working";
import ui from "@/components/ui.module.css";
import styles from "./page.module.css";

const isWrong = (turn: RunTurn) => turn.grade === "wrong" || turn.grade === "missed";
const isFinished = (turn: RunTurn) => turn.state !== "waiting" && turn.state !== "judging";

const EXAMPLE = process.env.NEXT_PUBLIC_USE_FAKE === "true";

export const metadata = { title: "실시간 테스트 · MARKER" };

export default async function RunPage({ params, searchParams }) {
  const base = Number((await searchParams).base);
  const runId = Number((await params).runId);
  const [run, early, runs] = await Promise.all([
    orNotFound(getRun(runId)),
    orNotFound(getRunTurns(runId)),
    getJudgeRuns(),
  ]);
  const info = runs.find((r) => r.runId === runId);

  const active = run.status === "queued" || run.status === "running";
  // 같이 받는 사이에 끝났으면 목록이 끝나기 전 것일 수 있어요. 끝난 뒤에는 새로 고치지 않으니 다시 받아요
  const turns = active ? early : await orNotFound(getRunTurns(runId));
  const stopping = active && run.stopRequested;
  // 올린 시험지로 하는 검사는 시작하기 전(queued)에만 멈출 수 있어요 (api.md "멈추기")
  const canStop =
    active && (run.status === "queued" || info?.autoQuestionSet || (EXAMPLE && runId >= 1000));
  const hasReport = run.status === "done" || (run.status === "stopped" && run.judged > 0);
  const finished = turns.filter(isFinished);
  const current = turns.find((turn) => turn.state === "judging");
  const previous = active ? finished.findLast((turn) => turn.answer) : undefined; // 바로 앞 대화
  const count = (grade: Grade) => turns.filter((turn) => turn.grade === grade).length;
  const correct = count("correct");
  const files = [...new Set(turns.flatMap((t) => t.evidence?.filename ?? []))];

  return (
    <>
      {active && <AutoRefresh seconds={EXAMPLE ? 1 : 5} />}
      {EXAMPLE && runId >= 1000 && <RestartExample runId={runId} />}
      {base > 0 && run.status === "done" && (
        <GoTo href={`/compare?base=${base}&target=${run.judgeRunId}`} />
      )}
      <PageHead title={info ? `${info.botName} ${info.botVersion} 실시간 테스트` : "실시간 테스트"}>
        {canStop && !stopping && <StopRun runId={runId} />}
        {hasReport && (
          <PageLink href={`/reports/${run.judgeRunId}`} className={ui.go}>
            리포트 보기 →
          </PageLink>
        )}
      </PageHead>

      <div className={ui.sum}>
        <div>
          {stopping ? <Working>멈추는 중</Working> : <RunStatusLabel status={run.status} />}
        </div>
        <div>
          <b>{run.judged}</b> / {run.total} 채점
        </div>
        <div>
          <i aria-hidden="true" className={`${styles.dot} ${styles.correct}`} />
          정답 <b>{correct}</b>
        </div>
        <div>
          <i aria-hidden="true" className={`${styles.dot} ${styles.partial}`} />
          부분 <b>{count("partial")}</b>
        </div>
        <div>
          <i aria-hidden="true" className={`${styles.dot} ${styles.wrong}`} />
          오답 <b>{count("wrong") + count("missed")}</b>
        </div>
        {run.judged > 0 && (
          <div>
            <small>
              {active ? "지금까지 정답률" : "정답률"} {percent(correct / run.judged)}
            </small>
          </div>
        )}
        {base > 0 && active && (
          <div>
            <small>끝나면 지난 결과와 비교해 드려요</small>
          </div>
        )}
      </div>

      {active && !stopping && run.judged === 0 && (
        <p className={ui.note}>
          지금은 검사가 다 끝나야 결과가 한꺼번에 나와요. 이 화면을 켜 두면 알아서 바뀌어요.
        </p>
      )}
      {run.status === "failed" && (
        <p className={ui.note}>검사를 끝내지 못했어요. 봇이 켜져 있는지 확인해 주세요.</p>
      )}
      {stopping && <p className={ui.note}>하던 질문까지만 끝내고 멈출게요.</p>}
      {run.status === "stopped" && (
        <p className={ui.note}>
          {run.stopReason === "time_limit" ? "2시간이 지나서 검사를 멈췄어요." : "검사를 멈췄어요."}{" "}
          {run.judged > 0
            ? "그때까지 채점한 질문은 리포트에서 볼 수 있어요."
            : "채점한 질문이 없어서 리포트는 없어요."}
        </p>
      )}

      <div className={styles.grid}>
        <section aria-labelledby="talk" className={styles.chat}>
          <div className={ui.tableTop}>
            <h2 id="talk">지금 대화</h2>
            {current && <span className={ui.note}>{TYPE_NAMES[current.type]}</span>}
          </div>
          <div className={`${styles.messages} ${current?.answer !== undefined ? styles.tall : ""}`}>
            {previous && (
              <>
                <div className={styles.ask}>
                  <small>MARKER</small>
                  <p>{previous.question}</p>
                </div>
                <div className={styles.answer}>
                  <small>{info?.botName ?? "봇"}</small>
                  <p>{previous.answer}</p>
                  <GradeChip turn={previous} />
                </div>
              </>
            )}
            {current ? (
              <>
                <div className={styles.ask}>
                  <small>MARKER</small>
                  <p>{current.question}</p>
                </div>
                <div className={styles.answer}>
                  <small>{info?.botName ?? "봇"}</small>
                  {current.answer ? (
                    <p>{current.answer}</p>
                  ) : (
                    <p className={styles.typing} role="img" aria-label="답을 기다리는 중">
                      <i />
                      <i />
                      <i />
                    </p>
                  )}
                </div>
                <p className={styles.status}>
                  {current.answer === null
                    ? "봇 답을 기다리고 있어요"
                    : "봇 답을 문서와 맞춰 보고 있어요"}
                </p>
              </>
            ) : (
              <p className={styles.status}>
                {run.status === "done"
                  ? "검사가 끝났어요. 질문을 누르면 나눈 대화를 볼 수 있어요."
                  : run.status === "queued"
                    ? "차례를 기다리고 있어요. 곧 봇에게 질문을 시작해요"
                    : active
                      ? "봇에게 질문하고 있어요"
                      : "진행 중인 대화가 없어요"}
              </p>
            )}
          </div>
        </section>

        <section aria-labelledby="list" className={ui.tableCard}>
          <div className={ui.tableTop}>
            <h2 id="list">{info?.questionSetName ?? "시험지"}</h2>
            <span className={ui.note}>질문 {turns.length}개</span>
          </div>
          <div className={styles.rows} role="region" aria-label="질문과 결과 표" tabIndex={0}>
            <table className={ui.table}>
              <thead>
                <tr>
                  <th scope="col">질문</th>
                  <th scope="col">결과</th>
                </tr>
              </thead>
              <tbody>
                {turns.map((turn) => (
                  <tr key={`${turn.questionId}-${turn.attempt}`}>
                    <td className={styles.question} title={turn.question}>
                      {hasReport && turn.turnId !== null ? (
                        <PageLink href={`/reports/${run.judgeRunId}/turns/${turn.turnId}`}>
                          {turn.question}
                        </PageLink>
                      ) : (
                        turn.question
                      )}
                      {turn.evidence && (
                        <span className={ui.sub}>
                          {turn.evidence.filename} {turn.evidence.page}쪽
                        </span>
                      )}
                    </td>
                    <td className={ui.nowrap}>
                      <TurnState turn={turn} />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      </div>

      <div className={styles.low}>
        <section className={ui.pad}>
          <h2>질문 종류별 진행</h2>
          {Object.entries(TYPE_NAMES).map(([type, name]) => {
            const all = turns.filter((turn) => turn.type === type).length;
            const done = finished.filter((turn) => turn.type === type).length;
            if (all === 0) return null;
            return (
              <label key={type} className={styles.progress}>
                <span>{name}</span>
                <progress max={all} value={done} />
                <span>
                  {done} / {all}
                </span>
              </label>
            );
          })}
        </section>
        <section className={ui.pad}>
          <h2>답이 적힌 문서</h2>
          {files.length === 0 ? (
            <p className={ui.note}>채점한 답이 나오면 여기에 문서가 보여요.</p>
          ) : (
            <ul className={styles.files}>
              {files.map((file) => {
                const same = turns.filter((turn) => turn.evidence?.filename === file);
                return (
                  <li key={file}>
                    <span>{file}</span>
                    <b>
                      질문 {same.length}개 · 오답 {same.filter(isWrong).length}개
                    </b>
                  </li>
                );
              })}
            </ul>
          )}
        </section>
      </div>
    </>
  );
}

function TurnState({ turn }: { turn: RunTurn }) {
  if (turn.state === "waiting") return <span className={ui.note}>대기</span>;
  if (turn.state === "judging") return <Working>채점 중</Working>;
  if (turn.state === "excluded") return <span className={ui.note}>점수에서 뺌</span>;
  return <GradeChip turn={turn} />;
}
