// A-1. 봇 등록 (주소 /bots/new). 내 봇의 "+ 봇 등록" 창과 같은 칸이에요.
import { PageLink } from "@/components/PageSwap";
import NewBotPageForm from "@/components/NewBotPageForm";
import ui from "@/components/ui.module.css";
import styles from "./page.module.css";

export const metadata = { title: "봇 등록 · MARKER" };

export default function NewBotPage() {
  return (
    <>
      <header>
        <PageLink href="/bots">← 내 봇으로</PageLink>
        <h1 className={ui.title}>봇 등록</h1>
      </header>
      <section aria-label="봇 등록" className={styles.card}>
        <NewBotPageForm />
      </section>
    </>
  );
}
