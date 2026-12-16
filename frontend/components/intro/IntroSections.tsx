// 소개페이지에 새로 넣은 칸들 (12/11 회의 · team-context.md 기준).
// 시안에 없던 칸이라 시안의 카드 모양을 빌려 썼어요.
import Link from "next/link";
import styles from "./Intro.module.css";
import ScoreCard from "@/components/ScoreCard";
import FixList from "@/components/FixList";
// 리포트 미리보기는 서버 데이터가 아니라 늘 같은 "예시"라서 가짜 JSON을 바로 써요
import sample from "@/fixtures/report.json";

// 2. 문제
export function Problem() {
  return (
    <section aria-labelledby="problem-title" className={styles.problem}>
      <div className={styles.problemInner}>
        <span className={styles.mono}>문제</span>
        <h2 id="problem-title" className={styles.h2}>
          챗봇은 쉽게 만들지만,
          <br />
          맞게 답하는지는 확인하기 어려워요
        </h2>
        <p className={styles.problemText}>
          문서와 맞게 답하는지 사람이 하나하나 물어보고 대조하려면 시간이 오래 걸려요. 버전을 고칠
          때마다 다시 해야 하고요.
        </p>
      </div>
    </section>
  );
}

// 4. 핵심 세 가지
const FEATURES = [
  {
    no: "01",
    title: "되묻기 · 꼬리질문",
    text: "봇이 되물으면 조건을 알려 주고, 답이 애매하면 한 번 더 물어요. 사람처럼 대화하며 확인해요.",
  },
  {
    no: "02",
    title: "근거 형광펜",
    text: "틀린 문장에 형광펜을 칠하고, 문서 원문을 바로 옆에 보여 줘요. 왜 틀렸는지 한눈에 보여요.",
  },
  {
    no: "03",
    title: "채점기 검증",
    text: "사람이 판정한 답과 MARKER의 판정이 얼마나 맞는지 숫자로 공개해요. 채점기도 채점받아요.",
  },
];

export function Features() {
  return (
    <section aria-labelledby="features-title" className={styles.features}>
      <div className={styles.blockInner}>
        <div className={styles.center}>
          <span className={styles.mono}>핵심 세 가지</span>
          <h2 id="features-title" className={styles.h2}>
            그냥 점수가 아니라
            <br />
            근거를 돌려드려요
          </h2>
        </div>
        <div className={styles.featureGrid}>
          {FEATURES.map((f) => (
            <article key={f.no} className={styles.featureCard}>
              <span className={styles.mono}>{f.no}</span>
              <h3>{f.title}</h3>
              <p>{f.text}</p>
            </article>
          ))}
        </div>
      </div>
    </section>
  );
}

// 5. 리포트 미리보기: 캡처 그림 대신 진짜 리포트 컴포넌트를 예시 데이터로 그려요.
// 리포트 화면을 고치면 여기도 저절로 같이 바뀌어요.
export function ReportPreview() {
  const report = sample as any;
  return (
    <section aria-labelledby="preview-title" className={styles.preview}>
      <div className={styles.blockInner}>
        <div className={styles.center}>
          <span className={styles.mono}>리포트 미리보기</span>
          <h2 id="preview-title" className={styles.h2}>
            검사가 끝나면
            <br />
            이런 리포트를 받아요
          </h2>
          <span className={styles.gray}>예시 데이터예요</span>
        </div>
        {/* inert: 미리보기 안의 링크를 누를 수 없게 막아요 (그림처럼만 보여 줌) */}
        <div className={styles.previewBox} inert>
          <ScoreCard summary={report.summary} />
          <FixList judgeRunId={report.judgeRunId} wrongTurns={report.wrongTurns} />
        </div>
      </div>
    </section>
  );
}

// 6. 요금
export function Pricing() {
  return (
    <section id="pricing" aria-labelledby="pricing-title" className={styles.pricing}>
      <div className={styles.blockInner}>
        <div className={styles.center}>
          <span className={styles.mono}>요금</span>
          <h2 id="pricing-title" className={styles.h2}>
            한 달 3번은 무료예요
          </h2>
        </div>
        <div className={styles.priceGrid}>
          <div className={styles.priceCardPoint}>
            <span className={styles.mono}>무료</span>
            <p className={styles.priceBig}>
              3번 <small>/ 한 달</small>
            </p>
            <p>한 번에 질문 30개까지 검사해요.</p>
            <Link href="/bots" className={styles.btnDark}>
              무료로 검사하기 <span className={styles.arrowInk}>→</span>
            </Link>
          </div>
          <div className={styles.priceCard}>
            <span className={styles.mono}>더 쓰고 싶다면</span>
            <p className={styles.priceBig}>유료 예정</p>
            <p>3번이 넘으면 유료로 바뀔 예정이에요. 지금은 준비 중이에요.</p>
          </div>
        </div>
      </div>
    </section>
  );
}

// 7. 개발자용 안내
export function DevBand() {
  return (
    <section aria-labelledby="dev-title" className={styles.devBand}>
      <div>
        <span className={`${styles.mono} ${styles.soft}`}>개발자라면</span>
        <h2 id="dev-title" className={styles.devTitle}>
          코드로 쓰고 싶다면
        </h2>
        <p className={styles.soft}>
          우리 서버 없이 내 PC와 GitHub에서 돌려요. 비용은 내 API 키로 LLM 비용만 내요.
        </p>
      </div>
      <Link href="/developers" className={styles.btnLight}>
        개발자용 보기 <span>→</span>
      </Link>
    </section>
  );
}
