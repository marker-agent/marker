// 로그인 (주소 /login). 웹 사용자만 써요. 개발자 모드는 로그인이 없어요.
import Link from "next/link";
import LoginButtons from "@/components/LoginButtons";
import Logo from "@/components/Logo";
import { mono, myeongjo, sans } from "@/styles/workFonts";
import styles from "./page.module.css";

export const metadata = { title: "로그인 · MARKER" };

// 오른쪽 약관 종이. 내용은 지어낸 거예요
const PAPERS: [number, [string, React.ReactNode][]][] = [
  [
    30,
    [
      [
        "제30조 (보장하지 않는 치료)",
        <>
          다음 치료비는 지급하지 않습니다.
          <br />
          1. 치과 치료
          <br />
          2. 외모를 고치려는 수술
          <br />
          3. 건강검진
        </>,
      ],
      [
        "제31조 (해외에서 다친 경우)",
        "해외에서 받은 치료는 응급 치료만 보장합니다. 영수증과 진단서의 번역본을 함께 냅니다.",
      ],
      [
        "제32조 (다른 보험이 있는 경우)",
        "같은 치료비를 보장하는 계약이 여럿이면 나누어 지급합니다.",
      ],
    ],
  ],
  [
    41,
    [
      [
        "제16조 (암 보장이 시작되는 날)",
        "계약일부터 90일이 지나기 전에 진단이 확정되면 암 진단비를 지급하지 않습니다.",
      ],
      ["제17조 (진단이 확정되는 때)", "조직 검사 결과를 보고한 날을 진단이 확정된 날로 봅니다."],
      ["제18조 (다시 진단받은 경우)", "처음 진단 뒤 2년이 지나 다시 진단되면 한 번 더 지급합니다."],
    ],
  ],
  [
    8,
    [
      [
        "제4조 (청약을 취소할 수 있는 기간)",
        "보험증권을 받은 날부터 15일 안에 청약을 취소할 수 있습니다.",
      ],
      ["제5조 (보험료를 돌려주는 때)", "취소를 접수한 날부터 3일 안에 낸 보험료를 돌려드립니다."],
    ],
  ],
  [
    12,
    [
      [
        "제11조 (계약 되살리기)",
        "해지된 날부터 3년 안에 다시 신청할 수 있습니다. 이때 밀린 보험료와 이자를 함께 냅니다.",
      ],
      [
        "제12조 (해지환급금)",
        <strong key="answer">
          해지된 날부터 <mark>15일 이내에</mark> 지급합니다.
        </strong>,
      ],
      [
        "제13조 (보험금을 받는 방법)",
        "보험금을 받으려면 청구서와 진단서를 회사에 냅니다. 서류는 우편이나 앱으로 낼 수 있습니다.",
      ],
      [
        "제14조 (서류를 확인하는 기간)",
        "서류를 받은 날부터 3일 안에 확인하고 결과를 알려 드립니다.",
      ],
    ],
  ],
];

export default function LoginPage() {
  return (
    <div className={`${mono.variable} ${sans.variable} ${myeongjo.variable} ${styles.page}`}>
      <main className={styles.left}>
        <Link href="/check" className={styles.logo}>
          <Logo />
        </Link>
        <div className={styles.middle}>
          <h1>
            챗봇의 틀린 답,
            <br />
            원문에서 찾아 드려요
          </h1>
          <p>봇이 문서와 다르게 답한 곳에 형광펜을 칠해 줘요.</p>
          <LoginButtons />
          <p className={styles.fine}>
            계속하면 이용약관에 동의하고, 개인정보 처리방침을 확인한 것으로 봅니다.
          </p>
          <Link href="/developers" className={styles.dev}>
            로그인 없이 내 PC에서 쓰기 →
          </Link>
        </div>
      </main>
      <div
        role="img"
        aria-label="챗봇은 30일 안에 돌려준다고 답했지만, 약관 12쪽에는 15일 이내라고 적혀 있어요"
        className={styles.right}
      >
        {PAPERS.map(([page, rules]) => (
          <div key={page} className={styles.paper}>
            <header>
              <span>건강보험 약관</span>
              <span>{page}쪽</span>
            </header>
            {rules.map(([title, text]) => (
              <section key={title}>
                <h2>{title}</h2>
                <p>{text}</p>
              </section>
            ))}
          </div>
        ))}
        <div className={styles.answer}>
          <small>보험 약관 안내봇</small>
          해지하신 날부터 <u>30일 안에</u> 돌려드려요.
        </div>
      </div>
    </div>
  );
}
