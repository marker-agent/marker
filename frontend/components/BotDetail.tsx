// 내 봇에서 고른 봇의 정보: 등록할 때 적은 것과, 버전마다 받은 정답률.
// 검사가 어디까지 됐는지는 실시간 테스트와 검사 기록에서 봐요.
import { useState } from "react";
import type { Bot, JudgeRun } from "@/lib/api";
import { latestDone, newestFirst, percent } from "@/lib/runs";
import AgainLink from "./AgainLink";
import { PageLink } from "./PageSwap";
import RateChart from "./RateChart";
import { RunLink } from "./RunStatus";
import ui from "./ui.module.css";
import styles from "./BotList.module.css";

const LONG = 90; // 이보다 긴 지시문은 앞부분만 보여 줘요

type Props = {
  versions: Bot[]; // 먼저 등록한 것부터
  runs: JudgeRun[]; // 이 봇의 모든 검사
  onBack: () => void; // 휴대폰에서 목록으로
};

export default function BotDetail({ versions, runs, onBack }: Props) {
  const [open, setOpen] = useState(false);
  const rows = versions.map((bot) => ({
    bot,
    done: latestDone(newestFirst(runs.filter((run) => run.botId === bot.botId))),
  }));
  const { bot } = rows.at(-1); // 지금 버전
  const shown = rows.findLast((row) => row.done); // 채점이 끝난 가장 최근 버전
  const points = rows.flatMap(({ bot: { botId, version }, done }) =>
    done && done.correctRate !== null ? [{ id: botId, version, rate: done.correctRate }] : [],
  );
  const name = `${bot.name} ${bot.version}`;
  const last = newestFirst(runs.filter((run) => run.botId === bot.botId))[0];

  // 주소는 꼭 적는 칸이라, 없으면 예시 화면이 남겨 두지 않은 거예요
  const none = bot.endpoint ? "안 적었어요" : "예시 화면이라 남겨 두지 않았어요";
  const { topic, audience, must, must_not, instructions } = bot.profile ?? {};
  const long = instructions && (instructions.length > LONG || instructions.split("\n").length > 2);
  const info = [
    ["주제", topic],
    ["대상", audience],
    ...(must ? [["꼭 할 것", must]] : []),
    ...(must_not ? [["하면 안 되는 것", must_not]] : []),
    ["지시문", instructions],
    ["주소", bot.endpoint],
  ];

  return (
    <section aria-label="고른 봇" className={styles.detail}>
      <button type="button" className={`${ui.go} ${styles.back}`} onClick={onBack}>
        ← 봇 목록
      </button>
      <header className={styles.top}>
        <h2>{bot.name}</h2>
        {!last && (
          <PageLink
            href={`/check?bot=${bot.botId}`}
            className={ui.goMain}
            aria-label={`${name} 검사하기`}
          >
            검사하기 →
          </PageLink>
        )}
        {last?.status === "done" && (
          <AgainLink botId={bot.botId} bot={name} changed={Boolean(bot.documentsChanged)} />
        )}
      </header>

      {/* 상자 크기는 늘 같아요. 내용이 더 길면 이 안에서만 내려요 */}
      <div className={styles.body} tabIndex={0} role="group" aria-label="봇 정보">
        <dl className={styles.info}>
          {info.map(([label, text]) => (
            <div key={label}>
              <dt>{label}</dt>
              <dd>
                {!text ? (
                  <span className={styles.none}>{none}</span>
                ) : label === "지시문" && long ? (
                  <>
                    <p className={open ? undefined : styles.cut}>{text}</p>
                    <button
                      type="button"
                      className={ui.go}
                      aria-expanded={open}
                      onClick={() => setOpen(!open)}
                    >
                      {open ? "접기" : "모두 보기"}
                    </button>
                  </>
                ) : (
                  text
                )}
              </dd>
            </div>
          ))}
          <div>
            <dt>버전</dt>
            <dd>
              {bot.version}
              {rows.length > 1 && <span className={styles.none}> (지금까지 {rows.length}개)</span>}
            </dd>
          </div>
          <div>
            <dt>정답률</dt>
            <dd className={styles.rate}>
              {shown && shown.done.correctRate !== null ? (
                <>
                  <b>{percent(shown.done.correctRate)}</b>
                  {shown.bot !== bot && <span className={styles.none}> ({shown.bot.version})</span>}
                </>
              ) : (
                <span className={styles.none}>아직 없어요</span>
              )}
              {shown && <RunLink run={shown.done} />}
            </dd>
          </div>
        </dl>
        <RateChart points={points} />
      </div>
    </section>
  );
}
