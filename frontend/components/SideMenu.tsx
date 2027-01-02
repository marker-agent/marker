"use client";
// 왼쪽 메뉴. 지금 주소를 알아야 해서(usePathname) 브라우저에서 그려요.
import { useEffect, useRef } from "react";
import { PageLink, useGoing } from "@/components/PageSwap";
import SampleSwitch from "@/components/SampleSwitch";
import { usePathname } from "next/navigation";
import styles from "./SideMenu.module.css";

// icon은 20×20 칸에 선으로 그리는 그림이에요 (svg path)
const GROUPS = [
  {
    name: "준비",
    items: [
      {
        label: "내 봇",
        href: "/bots",
        icon: "M3 4h14a1 1 0 0 1 1 1v8a1 1 0 0 1-1 1H8l-4 3v-3H3a1 1 0 0 1-1-1V5a1 1 0 0 1 1-1zM6 8.5h8",
      },
      {
        label: "문서",
        href: "/documents",
        icon: "M5 2h7l4 4v12H5zM12 2v4h4M8 10h5M8 13h5",
      },
      {
        label: "시험지",
        href: "/exam",
        icon: "M4 2h12v16H4zM7 6l1 1 2-2M7 11l1 1 2-2M12 6h2M12 11h2",
      },
    ],
  },
  {
    name: "시험",
    items: [
      {
        label: "새 검사",
        href: "/check",
        icon: "M10 2.5a7.5 7.5 0 1 0 0 15a7.5 7.5 0 1 0 0-15M10 6.5v7M6.5 10h7",
      },
      {
        label: "실시간 테스트",
        href: "/runs/latest",
        icon: "M2 10h3.5l2-5 4 10 2-5H18",
      },
    ],
  },
  {
    name: "결과",
    items: [
      {
        label: "검사 기록",
        href: "/runs",
        icon: "M2.5 10a7.5 7.5 0 1 0 15 0a7.5 7.5 0 1 0-15 0M10 5.5V10l3 2",
      },
      {
        label: "채점 리포트",
        href: "/reports",
        icon: "M5 2h7l4 4v12H5zM12 2v4h4M8 12l2 2 3.5-3.5",
      },
      {
        label: "비교",
        href: "/compare",
        icon: "M3 7h13M12.5 3.5 16 7l-3.5 3.5M17 13H4M7.5 9.5 4 13l3.5 3.5",
      },
    ],
  },
];
const DEV_ICON = "M7 6 3 10l4 4M13 6l4 4-4 4M11 4 9 16";

/** 지금 주소가 이 메뉴의 화면인지. /runs(검사 기록)와 /runs/3(실시간)은 다른 메뉴예요 */
function isHere(href: string, pathname: string): boolean {
  if (href === "/runs") return pathname === "/runs";
  if (href === "/runs/latest") return pathname.startsWith("/runs/");
  return pathname.startsWith(href);
}

function Icon({ path }: { path: string }) {
  return (
    <svg aria-hidden="true" width="20" height="20" viewBox="0 0 20 20" className={styles.icon}>
      <path d={path} />
    </svg>
  );
}

export default function SideMenu() {
  const now = usePathname();
  const pathname = useGoing() ?? now; // 누르자마자 그 메뉴로 표시해요
  const nav = useRef<HTMLElement>(null);

  // 좁은 화면에서는 메뉴가 옆으로 길어서, 지금 화면의 메뉴가 보이게 넘겨 둬요
  useEffect(() => {
    const here = nav.current?.querySelector<HTMLElement>('[aria-current="page"]');
    if (here) nav.current.scrollLeft = here.offsetLeft - nav.current.offsetLeft - 48;
  }, [pathname]);

  return (
    <aside className={styles.side}>
      <div className={styles.inner}>
        <div className={styles.top}>
          <PageLink href="/check" className={styles.logo}>
            MARKER<b>.</b>
          </PageLink>
          {/* 가짜 데이터로 볼 때는 숫자가 진짜 점수처럼 보이지 않게 꼭 알려 줘요 */}
          {process.env.NEXT_PUBLIC_USE_FAKE === "true" && (
            <SampleSwitch className={styles.sample} />
          )}
        </div>

        <nav ref={nav} aria-label="주 메뉴" className={styles.nav}>
          {GROUPS.map((group) => (
            <div key={group.name} className={styles.group}>
              <span className={styles.groupName}>{group.name}</span>
              {group.items.map((item) => (
                <PageLink
                  key={item.label}
                  href={item.href}
                  className={styles.item}
                  aria-current={isHere(item.href, pathname) ? "page" : undefined}
                >
                  <Icon path={item.icon} />
                  {item.label}
                </PageLink>
              ))}
            </div>
          ))}
          <div className={styles.group}>
            <PageLink href="/developers" className={styles.item}>
              <Icon path={DEV_ICON} />
              개발자 모드
            </PageLink>
          </div>
        </nav>

        {/* 로그인이 연결되면 여기에 이름 · 남은 무료 횟수 · 로그아웃을 보여 줘요 */}
        <div className={styles.account}>
          <span>한 달에 3번까지 무료예요</span>
          <PageLink href="/login">로그인</PageLink>
        </div>
      </div>
    </aside>
  );
}
