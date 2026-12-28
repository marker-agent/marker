"use client";
// 가짜 데이터로 볼 때만 나오는 표시. 누르면 평소 예시와 많은 예시를 바꿔요 (목록이 길 때의 화면을 보려고).
import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { isMany, setMany } from "@/lib/api/fakeBots";

export default function SampleSwitch({ className }: { className: string }) {
  const router = useRouter();
  const [many, setShown] = useState(false);

  useEffect(() => {
    isMany().then(setShown);
  }, []);

  return (
    <button
      type="button"
      className={className}
      aria-pressed={many}
      title={many ? "누르면 평소 예시로 돌아가요" : "누르면 예시를 많이 넣어 봐요"}
      onClick={() => {
        setMany(!many);
        setShown(!many);
        router.refresh();
      }}
    >
      {many ? "예시 많이" : "예시 데이터"}
    </button>
  );
}
