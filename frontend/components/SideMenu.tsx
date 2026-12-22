"use client";
// 왼쪽 메뉴. 지금 주소를 알아야 해서(usePathname) 브라우저에서 그려요.
import Link from "next/link";
import { usePathname } from "next/navigation";
import styles from "./SideMenu.module.css";

// match: 이 글자로 시작하는 주소면 켜진 메뉴예요. href가 없으면 아직 안 만든 화면(준비 중)이에요.
// TODO: 실시간 · 리포트 · 비교의 번호는 가짜 데이터 번호예요. 검사 기록 화면이 생기면 마지막 검사로 바꿔요.
const GROUPS = [
  {
    name: "준비",
    items: [
      { label: "내 봇", href: "/bots", match: "/bots" },
      { label: "문서" },
      { label: "봇 설명서" },
    ],
  },
  {
    name: "시험",
    items: [
      { label: "시험지" },
      { label: "직접 물어보기" },
      { label: "실시간 테스트", href: "/runs/3", match: "/runs" },
    ],
  },
  {
    name: "결과",
    items: [
      { label: "검사 기록" },
      { label: "채점 리포트", href: "/reports/7", match: "/reports" },
      { label: "비교", href: "/compare?base=5&target=7", match: "/compare" },
    ],
  },
];

export default function SideMenu() {
  const pathname = usePathname();

  return (
    <aside className={styles.side}>
      <div className={styles.inner}>
        <Link href="/" className={styles.logo}>
          MARKER<b>.</b>
        </Link>

        <nav aria-label="주 메뉴" className={styles.nav}>
          {GROUPS.map((group) => (
            <div key={group.name} className={styles.group}>
              <span className={styles.groupName}>{group.name}</span>
              {group.items.map((item) =>
                item.href ? (
                  <Link
                    key={item.label}
                    href={item.href}
                    className={styles.item}
                    aria-current={pathname.startsWith(item.match) ? "page" : undefined}
                  >
                    {item.label}
                  </Link>
                ) : (
                  <span key={item.label} className={styles.soon}>
                    {item.label} <small>준비 중</small>
                  </span>
                ),
              )}
            </div>
          ))}
          <div className={styles.group}>
            <Link href="/developers" className={styles.item}>
              개발자 모드
            </Link>
          </div>
        </nav>

        {/* 로그인이 연결되면 여기에 이름 · 남은 무료 횟수 · 로그아웃을 보여 줘요 */}
        <div className={styles.account}>
          <span>한 달에 3번까지 무료예요</span>
          <Link href="/login">로그인</Link>
        </div>
      </div>
    </aside>
  );
}
