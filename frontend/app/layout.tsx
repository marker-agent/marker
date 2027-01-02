// 모든 페이지를 감싸는 공통 틀. 글꼴 · 공통 CSS를 여기서 한 번만 붙여요.
import { Geist, Geist_Mono, Nanum_Pen_Script, Noto_Sans_KR } from "next/font/google";
import "@/styles/globals.css";

// next/font는 글꼴 파일을 빌드할 때 내려받아 우리 서버에서 줘요 (구글에 매번 안 물음).
// variable 이름은 tokens.css의 --font-sans · --font-mono가 가져다 써요.
const geist = Geist({ subsets: ["latin"], variable: "--font-geist" });
const geistMono = Geist_Mono({ subsets: ["latin"], variable: "--font-geist-mono" });
const notoKr = Noto_Sans_KR({
  weight: ["400", "500", "700"],
  variable: "--font-noto-kr",
  preload: false,
});
// 빈 화면 · 안내 메모에만 쓰는 손글씨
const nanumPen = Nanum_Pen_Script({
  weight: "400",
  variable: "--font-nanum-pen",
  preload: false,
});
const fonts = [geist, geistMono, notoKr, nanumPen].map((f) => f.variable).join(" ");

export const metadata = {
  title: "MARKER",
  description: "챗봇 검증 에이전트",
};

// suppressHydrationWarning: 평가 화면의 테마를 그리기 전에 html에 붙여서, 서버가 그린 것과 달라요
export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="ko" className={fonts} suppressHydrationWarning>
      <body>{children}</body>
    </html>
  );
}
