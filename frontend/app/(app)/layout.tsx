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
          </main>
        </div>
      </div>
    </PageSwapProvider>
  );
}
