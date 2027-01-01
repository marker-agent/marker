// 평가 화면과 로그인 화면의 글꼴 (새 시안)
import { JetBrains_Mono, Nanum_Myeongjo } from "next/font/google";
import localFont from "next/font/local";

// 번호와 숫자에 쓰는 글꼴. 이 화면들에서만 받아요
export const mono = JetBrains_Mono({ subsets: ["latin"], variable: "--font-work-mono" });

// 시안의 글꼴. 자주 쓰는 글자만 담긴 공식 파일이고, 없는 글자는 Noto로 나와요
export const sans = localFont({
  src: [
    { path: "./fonts/Pretendard-Regular.subset.woff2", weight: "400" },
    { path: "./fonts/Pretendard-Medium.subset.woff2", weight: "500" },
    { path: "./fonts/Pretendard-SemiBold.subset.woff2", weight: "600" },
    { path: "./fonts/Pretendard-Bold.subset.woff2", weight: "700" },
  ],
  variable: "--font-work-sans",
});

// 로그인 화면의 약관 종이
export const myeongjo = Nanum_Myeongjo({
  weight: ["400", "700"],
  variable: "--font-myeongjo",
  preload: false,
});
