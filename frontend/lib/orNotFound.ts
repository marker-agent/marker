// 서버가 "없는 번호"(judge_run_not_found · turn_not_found …)라고 하면 "찾는 결과가 없어요" 화면으로 보내요.
// 다른 에러(연결 끊김 등)는 그대로 던져서 error.tsx가 보여 줘요.
import { notFound } from "next/navigation";

export async function orNotFound<T>(promise: Promise<T>): Promise<T> {
  try {
    return await promise;
  } catch (error) {
    if (error?.code?.endsWith("_not_found")) notFound();
    throw error;
  }
}

/** 서버에 아직 없는 기능(404)이면 null을 줘요. 화면은 null이면 "준비 중"을 보여 줘요 */
export async function orSoon<T>(promise: Promise<T>): Promise<T | null> {
  try {
    return await promise;
  } catch (error) {
    if (error?.code === "not_built") return null;
    throw error;
  }
}
