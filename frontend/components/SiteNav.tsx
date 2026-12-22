// 소개 · 자세히 보기가 같이 쓰는 위쪽 메뉴. 한 부품이라 화면을 옮겨도 글자 자리가 안 바뀌어요.
import Link from "next/link";
import styles from "./SiteNav.module.css";

const ITEMS = [
  { id: "how-it-works", label: "작동 방식" },
  { id: "usage", label: "사용법" },
  { id: "trust", label: "검증 방식" },
  { id: "pricing", label: "요금" },
];

/** current: 자세히 보기에서 열려 있는 탭. 없으면 다른 화면이라 /guide로 옮겨 가요 */
export default function SiteNav({ current }: { current?: string }) {
  return (
    <nav aria-label="소개 메뉴" className={styles.nav}>
      {ITEMS.map(({ id, label }) =>
        current ? (
          // 같은 화면 안에서는 <a>라야 탭을 바꾸는 hashchange가 일어나요
          <a
            key={id}
            href={`#${id}`}
            data-label={label}
            className={styles.item}
            aria-current={id === current ? "page" : undefined}
          >
            {label}
          </a>
        ) : (
          <Link key={id} href={`/guide#${id}`} data-label={label} className={styles.item}>
            {label}
          </Link>
        ),
      )}
      <span className={styles.account}>
        <Link href="/login">로그인</Link>
        <Link href="/login" className={styles.register}>
          봇 등록하기 <span className={styles.arrow}>→</span>
        </Link>
      </span>
    </nav>
  );
}
