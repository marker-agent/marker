// 봇 설명서 (주소 /brief). 설명서는 봇을 등록할 때 같이 저장되고, 등록한 뒤에 고치는 API가 아직 없어서 여기 저장은 준비 중이에요.
// 저장이 될 때까지 왼쪽 메뉴에서는 빼 뒀어요 (SideMenu.tsx).
import BriefFields from "@/components/BriefFields";
import SoonButton from "@/components/SoonButton";
import ui from "@/components/ui.module.css";
import styles from "./page.module.css";

export const metadata = { title: "봇 설명서 · MARKER" };

export default function BriefPage() {
  return (
    <>
      <header className={ui.head}>
        <div>
          <h1 className={ui.title}>봇 설명서</h1>
          <p className={ui.meta}>어떤 봇인지 알려 주세요. 모두 선택이라 비워 둬도 돼요.</p>
        </div>
        <SoonButton dark message="저장은 준비 중이에요. 적은 내용은 저장되지 않았어요.">
          저장
        </SoonButton>
      </header>

      <div className={styles.two}>
        <section aria-label="설명서 쓰기" className={`${ui.pad} ${styles.form}`}>
          <BriefFields />
        </section>
        <aside className={ui.pad}>
          <h2>이 설명서로 하는 일</h2>
          <p>
            주제와 대상을 보고 질문을 만들 거예요. 지시문은 답마다 지켰는지 따로 보고, 어기면 점수와
            따로 <b>주의</b> 표시를 붙일 거예요.
          </p>
          <p className={ui.note}>설명서로 질문을 만들고 확인하는 기능은 준비 중이에요.</p>
        </aside>
      </div>
    </>
  );
}
