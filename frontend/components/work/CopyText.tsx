"use client";
// 글을 복사하는 단추. 누르면 잠깐 "복사했어요"로 바뀌어요.
import { useEffect, useState } from "react";

/** https가 아닌 주소에서는 clipboard가 아예 없어서 옛 방법으로 복사해요 */
async function copy(text: string): Promise<boolean> {
  try {
    await navigator.clipboard.writeText(text);
    return true;
  } catch {
    const box = document.createElement("textarea");
    const back = document.activeElement as HTMLElement | null;
    box.value = text;
    box.style.cssText = "position:fixed;opacity:0";
    document.body.append(box);
    box.select();
    const done = document.execCommand("copy");
    box.remove();
    back?.focus({ preventScroll: true });
    return done;
  }
}

export default function CopyText({
  name,
  text,
  disabled,
}: {
  name: string;
  /** 누를 때 만들어요 */
  text: () => string;
  disabled?: boolean;
}) {
  const [said, setSaid] = useState<string | null>(null);
  useEffect(() => {
    if (!said) return;
    const timer = setTimeout(() => setSaid(null), 2000);
    return () => clearTimeout(timer);
  }, [said]);
  return (
    <button
      type="button"
      disabled={disabled}
      title="내 AI에게 붙여 넣을 글로 복사해요"
      onClick={async () => setSaid((await copy(text())) ? "복사했어요" : "복사하지 못했어요")}
    >
      {said ?? name}
    </button>
  );
}
