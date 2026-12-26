// 자세히 보기 (주소 /guide). 탭 네 개: #how-it-works · #usage · #trust · #pricing
import Link from "next/link";
import Guide from "@/components/guide/Guide";
import Logo from "@/components/Logo";
import styles from "@/components/guide/Guide.module.css";

export const metadata = { title: "자세히 보기 · MARKER" };

export default function GuidePage() {
  return (
    <div className={styles.page}>
      <div className={styles.band}>
        <div className={styles.bar}>
          <span className={styles.mono}>Chatbot Verification Agent</span>
          <Link href="/developers" className={styles.devLink}>
            <span aria-hidden="true">&gt;_</span>For developers
          </Link>
        </div>
      </div>
      <Guide />
      <footer className={styles.footer}>
        <div>
          <span>
            <Logo onDark wordOnly /> · Proof, not opinion.
          </span>
          <span>© 2026 MARKER · Team MARKER</span>
        </div>
      </footer>
    </div>
  );
}
