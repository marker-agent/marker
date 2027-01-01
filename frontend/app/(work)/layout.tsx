// 평가 화면의 틀: 왼쪽 평가 기록 + 나머지(가운데 결과 · 오른쪽 원문)는 page가 그려요.
// 다른 화면들은 아직 (app)의 예전 틀을 써요. 새 시안으로 하나씩 이쪽으로 옮겨요 (#388).
import { PageSwapProvider } from "@/components/PageSwap";
import Desk from "@/components/work/Desk";
import { FIRST_LOOK } from "@/components/work/look";
import { getJudgeRuns } from "@/lib/api";
import { mono, sans } from "@/styles/workFonts";
import styles from "./layout.module.css";

export const dynamic = "force-dynamic";

export default async function WorkLayout({ children }: { children: React.ReactNode }) {
  // 기록을 못 가져와도 결과는 볼 수 있게, 왼쪽에만 알려 줘요
  const runs = await getJudgeRuns().catch(() => null);
  return (
    <PageSwapProvider>
      <script dangerouslySetInnerHTML={{ __html: FIRST_LOOK }} />
      {/* work: 어두운 테마의 색을 바꿔 끼우는 자리 (styles/tokens.css) */}
      <Desk className={`work ${mono.variable} ${sans.variable} ${styles.desk}`} runs={runs}>
        {children}
      </Desk>
    </PageSwapProvider>
  );
}
