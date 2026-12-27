// 로그인한 뒤 쓰는 화면들의 틀: 왼쪽 메뉴 + 내용.
// (app)처럼 괄호로 감싼 폴더는 주소에 안 들어가요. /bots · /reports/7 주소는 그대로예요.
import PageSwap, { PageSwapProvider } from "@/components/PageSwap";
import SideMenu from "@/components/SideMenu";
import styles from "./layout.module.css";

// 검사 결과는 계속 바뀌어서, 빌드할 때 미리 그려 두지 않고 열 때마다 새로 가져와요
export const dynamic = "force-dynamic";

export default function AppLayout({ children }: { children: React.ReactNode }) {
  return (
    <PageSwapProvider>
      {" "}
      <div className={styles.desk}>
        <div className={styles.frame}>
          <SideMenu />
          <main className={styles.main}>
            <PageSwap>{children}</PageSwap>
            {/* 가짜 데이터로 볼 때는 숫자가 진짜 점수처럼 보이지 않게 꼭 알려 줘요 */}
            {process.env.NEXT_PUBLIC_USE_FAKE === "true" && (
              <p className={styles.sample}>
                예시 화면이에요. 봇, 질문, 답, 점수는 모두 지어낸 거예요.
              </p>
            )}
          </main>
        </div>
      </div>
    </PageSwapProvider>
  );
}
