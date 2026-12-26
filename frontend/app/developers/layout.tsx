// 개발자 페이지들의 틀 (소개 · 사용 가이드): 어두운 바탕 + 위 메뉴 + 바닥글
import Link from "next/link";
import styles from "@/components/dev/dev.module.css";

export default function DevelopersLayout({ children }: { children: React.ReactNode }) {
  return (
    <div className={styles.page}>
      <header className={styles.header}>
        <div>
          <span className={styles.logo}>
            <Link href="/">
              MARKER<span className={styles.point}>.</span>
            </Link>
            <Link href="/developers" className={styles.logoSub}>
              developers
            </Link>
          </span>
          <nav aria-label="개발자 메뉴">
            <Link href="/developers#install">설치</Link>
            <Link href="/developers/guide">사용 가이드</Link>
            <Link href="/bots">웹에서 쓰기</Link>
          </nav>
        </div>
      </header>
      {children}
      <footer className={styles.footer}>
        <div>
          <span>
            MARKER<span className={styles.point}>.</span> · Proof, not opinion.
          </span>
          <span>명령 뒤에 보이는 출력은 예시예요.</span>
        </div>
      </footer>
    </div>
  );
}
