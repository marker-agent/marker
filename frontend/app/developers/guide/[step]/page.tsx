// 개발자 사용 가이드 한 단계 (주소 /developers/guide/install …). 글은 components/dev/guideSteps.tsx에 있어요.
import Link from "next/link";
import { notFound } from "next/navigation";
import { STEPS } from "@/components/dev/guideSteps";
import styles from "@/components/dev/dev.module.css";

export function generateStaticParams() {
  return STEPS.map((s) => ({ step: s.slug }));
}

export async function generateMetadata({ params }) {
  const { step } = await params;
  const found = STEPS.find((s) => s.slug === step);
  return { title: `${found?.title ?? "사용 가이드"} · MARKER 개발자` };
}

export default async function GuideStepPage({ params }) {
  const { step } = await params;
  const i = STEPS.findIndex((s) => s.slug === step);
  if (i < 0) notFound();
  const { title, soon, Body } = STEPS[i];
  const prev = STEPS[i - 1];
  const next = STEPS[i + 1];

  return (
    <div className={styles.layout}>
      <nav className={styles.toc} aria-label="가이드 목차">
        <b>목차</b>
        {STEPS.map((s, n) => (
          <Link
            key={s.slug}
            href={`/developers/guide/${s.slug}`}
            aria-current={n === i ? "page" : undefined}
          >
            {n + 1}. {s.title}
          </Link>
        ))}
      </nav>
      <main className={styles.article}>
        <p className={styles.kicker}>개발자 모드 사용 가이드</p>
        <h1>
          <span className={styles.no}>{i + 1}</span>
          {title}
          {soon && <span className={styles.tag}>준비 중</span>}
        </h1>
        <Body />
        <nav className={styles.prevNext} aria-label="이전 · 다음">
          {prev && (
            <Link href={`/developers/guide/${prev.slug}`}>
              <small>← 이전</small>
              {i}. {prev.title}
            </Link>
          )}
          {next && (
            <Link href={`/developers/guide/${next.slug}`} className={styles.next}>
              <small>다음 →</small>
              {i + 2}. {next.title}
            </Link>
          )}
        </nav>
      </main>
    </div>
  );
}
