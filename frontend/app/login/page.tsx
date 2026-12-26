// 로그인 (주소 /login). 웹 사용자만 써요. 개발자 모드는 로그인이 없어요.
import Link from "next/link";
import LoginButtons from "@/components/LoginButtons";
import Logo from "@/components/Logo";
import styles from "./page.module.css";

export const metadata = { title: "로그인 · MARKER" };

export default function LoginPage() {
  return (
    <div className={styles.page}>
      <main className={styles.left}>
        <Link href="/" className={styles.logo}>
          <Logo />
        </Link>
        <div className={styles.middle}>
          <h1>
            로그인하고
            <br />내 챗봇을 검사해 보세요
          </h1>
          <p>
            처음이어도 아래 버튼만 누르면 돼요. 계정이 바로 만들어지고, 한 달에 3번까지 무료예요.
          </p>
          <LoginButtons />
          <p className={styles.fine}>
            이름과 이메일만 받아요. GitHub로 로그인해도 코드는 보지 않아요.
          </p>
          <p className={styles.dev}>
            개발자라서 내 컴퓨터에서 돌리고 싶다면 로그인이 필요 없어요.{" "}
            <Link href="/developers">개발자 모드 보기 →</Link>
          </p>
        </div>
      </main>

      <section aria-labelledby="steps-title" className={styles.right}>
        <h2 id="steps-title">로그인하면 이렇게 진행돼요</h2>
        <ol>
          <li>
            <b>1. 봇 주소와 문서를 넣어요</b>
            <span>봇이 답할 때 보는 약관, 안내문 같은 PDF면 돼요.</span>
          </li>
          <li>
            <b>2. MARKER가 대신 물어봐요</b>
            <span>문서를 읽고 질문을 만들어서 봇에게 보내요.</span>
          </li>
          <li>
            <b>3. 틀린 답을 확인해요</b>
            <span>틀린 답을 골라 주고, 문서 몇 쪽과 다른지 보여 줘요.</span>
            <div className={styles.example}>
              <small>봇 답</small>
              <p>
                진료받은 날부터 <mark>1년 안에</mark> 청구하시면 돼요.
              </p>
              <small>실손의료보험 약관 12쪽에는 3년이라고 적혀 있어요.</small>
            </div>
          </li>
        </ol>
        <p className={styles.fine}>예시예요. 약관 내용은 지어낸 거예요.</p>
      </section>
    </div>
  );
}
