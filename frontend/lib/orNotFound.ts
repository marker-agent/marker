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
