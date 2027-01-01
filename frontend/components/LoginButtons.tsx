"use client";
// Google · GitHub 로그인 버튼. 서버에 로그인이 아직 없어서(api.md "나중에 만들 것") 누르면 준비 중이라고 알려 줘요.
// TODO: 서버 로그인이 생기면 onClick 대신 서버의 로그인 주소로 보내요.
import Link from "next/link";
import { useState } from "react";
import styles from "./LoginButtons.module.css";

export default function LoginButtons() {
  const [clicked, setClicked] = useState("");

  return (
    <div className={styles.box}>
      <button type="button" className={styles.google} onClick={() => setClicked("Google")}>
        <GoogleLogo /> Google로 계속하기
      </button>
      <button type="button" className={styles.github} onClick={() => setClicked("GitHub")}>
        <GitHubLogo /> GitHub로 계속하기
      </button>
      <p role="status" className={styles.status}>
        {clicked && (
          <>
            {clicked} 로그인은 준비 중이에요. 지금은 <Link href="/check">로그인 없이 둘러보기</Link>
          </>
        )}
      </p>
    </div>
  );
}

function GoogleLogo() {
  return (
    <svg width="20" height="20" viewBox="0 0 48 48" aria-hidden="true">
      <path
        fill="#4285F4"
        d="M45.1 24.5c0-1.6-.1-3.1-.4-4.5H24v8.5h11.8a10 10 0 0 1-4.4 6.6v5.500h7.100c4.200-3.800 6.600-9.500 6.600-16.100z"
      />
      <path
        fill="#34A853"
        d="M24 46c5.900 0 10.900-2 14.500-5.400l-7.100-5.500c-2 1.300-4.500 2.100-7.400 2.100-5.700 0-10.500-3.900-12.300-9H4.400v5.700A22 22 0 0 0 24 46z"
      />
      <path
        fill="#FBBC05"
        d="M11.700 28.200a13.200 13.200 0 0 1 0-8.400v-5.700H4.400a22 22 0 0 0 0 19.800z"
      />
      <path
        fill="#EA4335"
        d="M24 10.700c3.200 0 6.100 1.100 8.400 3.300l6.300-6.300C34.900 4.200 29.900 2 24 2A22 22 0 0 0 4.400 14.100l7.300 5.700c1.800-5.200 6.600-9.100 12.300-9.100z"
      />
    </svg>
  );
}

function GitHubLogo() {
  return (
    <svg width="20" height="20" viewBox="0 0 16 16" fill="currentColor" aria-hidden="true">
      <path d="M8 0C3.580 0 0 3.580 0 8c0 3.540 2.290 6.530 5.470 7.590.4.070.55-.17.55-.38 0-.19-.010-.82-.010-1.490-2.010.37-2.530-.49-2.690-.94-.090-.23-.48-.94-.82-1.130-.28-.15-.68-.52-.010-.53.63-.010 1.080.58 1.230.82.72 1.210 1.870.87 2.330.66.070-.52.28-.87.51-1.070-1.780-.2-3.640-.89-3.640-3.950 0-.87.31-1.590.82-2.150-.080-.2-.36-1.020.080-2.120 0 0 .67-.21 2.200.82a7.600 7.600 0 0 1 4 0c1.530-1.040 2.200-.82 2.200-.82.44 1.100.16 1.920.080 2.120.51.56.82 1.270.82 2.150 0 3.070-1.870 3.750-3.650 3.950.29.25.54.73.54 1.480 0 1.070-.010 1.930-.010 2.200 0 .21.15.46.55.38A8 8 0 0 0 16 8c0-4.420-3.580-8-8-8z" />
    </svg>
  );
}
