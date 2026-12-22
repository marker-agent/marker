"use client";
// 자세히 보기의 탭. 주소의 # 뒤 이름으로 어느 탭인지 정해서, 링크로 바로 그 탭을 열 수 있어요.
import { useEffect, useState } from "react";
import Link from "next/link";
import styles from "./Guide.module.css";
import { HowItWorks, Usage, Trust, Pricing } from "./panes";

const TABS = [
  { id: "how-it-works", label: "작동 방식", Pane: HowItWorks },
  { id: "usage", label: "사용법", Pane: Usage },
  { id: "trust", label: "검증 방식", Pane: Trust },
  { id: "pricing", label: "요금", Pane: Pricing },
];

export default function Guide() {
  const [current, setCurrent] = useState(TABS[0].id);

  useEffect(() => {
    const read = () => {
      const id = location.hash.slice(1);
      setCurrent(TABS.some((t) => t.id === id) ? id : TABS[0].id);
      window.scrollTo(0, 0);
    };
    read();
    window.addEventListener("hashchange", read);
    return () => window.removeEventListener("hashchange", read);
  }, []);

  return (
    <>
      <header className={styles.header}>
        <div className={styles.bar}>
          <Link href="/" className={styles.logo}>
            MARKER<b>.</b>
          </Link>
          <nav aria-label="자세히 보기 메뉴">
            {TABS.map((t) => (
              <a key={t.id} href={`#${t.id}`} aria-current={t.id === current ? "page" : undefined}>
                {t.label}
              </a>
            ))}
            <Link href="/login" className={styles.register}>
              봇 등록하기 <span className={styles.point}>→</span>
            </Link>
          </nav>
        </div>
      </header>
      <main>
        {TABS.map(({ id, label, Pane }) => (
          <section key={id} aria-label={label} hidden={id !== current} className={styles.pane}>
            <Pane />
          </section>
        ))}
      </main>
    </>
  );
}
