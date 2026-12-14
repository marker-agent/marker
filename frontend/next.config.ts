import type { NextConfig } from "next";

// API 라우트 · 서버 액션은 쓰지 않아요 (FastAPI가 따로 있음).
const nextConfig: NextConfig = {
  // 개발 중 화면 왼쪽 아래에 뜨는 Next.js "N" 버튼을 숨겨요. 에러가 나면 에러 창은 그대로 떠요.
  devIndicators: false,
};

export default nextConfig;
