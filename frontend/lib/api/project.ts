// 로그인이 아직 없어서 프로젝트는 하나로 정해 둬요. 로그인이 생기면 내 프로젝트 번호로 바꿔요.
// DB마다 번호가 달라서 .env의 NEXT_PUBLIC_PROJECT_ID로 바꿀 수 있어요.
export const PROJECT_ID = Number(process.env.NEXT_PUBLIC_PROJECT_ID ?? 1);
