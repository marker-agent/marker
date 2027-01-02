// 개발자 Docs 한 단계 (주소 /developers/docs/install …). 글은 components/dev/docsSteps.tsx에 있어요.
import Link from "next/link";
import { notFound } from "next/navigation";
import { STEPS } from "@/components/dev/docsSteps";
import styles from "@/components/dev/dev.module.css";

export function generateStaticParams() {
  return STEPS.map((s) => ({ step: s.slug }));
}

export async function generateMetadata({ params }) {
  const { step } = await params;
  const found = STEPS.find((s) => s.slug === step);
  return { title: `${found?.title ?? "Docs"} · MARKER 개발자` };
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
      <nav className={styles.toc} aria-label="Docs 목차">
        <b>목차</b>
        {STEPS.map((s, n) => (
          <Link
            key={s.slug}
            href={`/developers/docs/${s.slug}`}
            aria-current={n === i ? "page" : undefined}
          >
            {n + 1}. {s.title}
          </Link>
        ))}
      </nav>
      <main className={styles.article}>
        <p className={styles.kicker}>Docs</p>
        <h1>
          <span className={styles.no}>{i + 1}</span>
          {title}
          {soon && <span className={styles.tag}>준비 중</span>}
        </h1>
        <Body />
        <nav className={styles.prevNext} aria-label="이전 · 다음">
          {prev && (
            <Link href={`/developers/docs/${prev.slug}`}>
              <small>← 이전</small>
              {i}. {prev.title}
            </Link>
          )}
          {next && (
            <Link href={`/developers/docs/${next.slug}`} className={styles.next}>
              <small>다음 →</small>
              {i + 2}. {next.title}
            </Link>
          )}
        </nav>
      </main>
    </div>
  );
}
