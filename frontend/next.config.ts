import type { NextConfig } from "next";

// API 라우트 · 서버 액션은 쓰지 않아요 (FastAPI가 따로 있음).
const nextConfig: NextConfig = {
  // 개발 중 화면 왼쪽 아래에 뜨는 Next.js "N" 버튼을 숨겨요. 에러가 나면 에러 창은 그대로 떠요.
  devIndicators: false,

  // 브라우저가 부른 /api를 FastAPI로 넘겨줘요. 주소가 같아져서 서버에 CORS 설정이 없어도 돼요.
  async rewrites() {
    const server = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";
    return [{ source: "/api/:path*", destination: `${server}/api/:path*` }];
  },
  // 연결 확인은 서버가 봇을 30초까지 기다려서, 넘겨주는 쪽은 그보다 오래 기다려요
  experimental: { proxyTimeout: 40_000 },
};

export default nextConfig;
