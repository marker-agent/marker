// A-1. 봇 등록 (주소 /bots/new): 설명서 → 연결 → 문서 → 질문 수
// 서버의 봇 등록 · 문서 올리기가 아직 합쳐지지 않아서, 버튼은 준비 중이라고만 알려 줘요.
import Link from "next/link";
import BriefFields from "@/components/BriefFields";
import SoonButton from "@/components/SoonButton";
import ui from "@/components/ui.module.css";
import styles from "./page.module.css";

export default function NewBotPage() {
  return (
    <>
      <header>
        <Link href="/bots">← 내 봇으로</Link>
        <h1 className={ui.title}>봇 등록</h1>
      </header>

      <div className={styles.form}>
        <section aria-labelledby="s1" className={styles.step}>
          <h2 id="s1">
            <span>01</span>봇 설명서
          </h2>
          <p>어떤 봇인지 알려 주세요. 다 선택이라 비워 두고 넘어가도 돼요.</p>
          <BriefFields />
        </section>

        <section aria-labelledby="s2" className={styles.step}>
          <h2 id="s2">
            <span>02</span>봇 연결
          </h2>
          <div className={styles.pair}>
            <label className={ui.field}>
              이름
              <input className={ui.input} name="name" placeholder="예: 도서관 안내봇" />
            </label>
            <label className={ui.field}>
              버전 이름
              <input className={ui.input} name="version" placeholder="예: 12월 첫 버전" />
            </label>
          </div>
          <label className={ui.field}>
            <span>
              봇 주소{" "}
              <small>
                질문을 보낼 주소예요. 모르면 봇을 만든 개발자에게 &ldquo;API 주소&rdquo;를 물어봐
                주세요
              </small>
            </span>
            <input
              className={ui.input}
              name="endpoint"
              type="url"
              placeholder="https://bot.example.com/chat"
            />
          </label>
          <SoonButton message="연결 확인은 준비 중이에요.">연결 확인</SoonButton>
        </section>

        <section aria-labelledby="s3" className={styles.step}>
          <h2 id="s3">
            <span>03</span>문서
          </h2>
          <p>봇이 답할 때 보는 문서를 넣어 주세요. 이 문서로 질문을 만들고 채점해요.</p>
          <SoonButton message="문서 올리기는 준비 중이에요.">PDF 파일 고르기</SoonButton>
        </section>

        <section aria-labelledby="s4" className={styles.step}>
          <h2 id="s4">
            <span>04</span>질문 수
          </h2>
          <label className={styles.count}>
            <b>몇 개 물어볼까요?</b>
            <span>
              <input
                className={ui.input}
                name="questions"
                type="number"
                min={1}
                max={30}
                defaultValue={30}
              />{" "}
              개
            </span>
          </label>
          <p className={ui.note}>무료 체험은 한 번에 30개까지예요.</p>
        </section>

        <div className={styles.foot}>
          <SoonButton dark message="검사 시작은 준비 중이에요. 적은 내용은 저장되지 않았어요.">
            검사 시작 →
          </SoonButton>
        </div>
      </div>
    </>
  );
}
