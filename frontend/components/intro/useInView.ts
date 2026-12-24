// "화면에 보이면 한 번" 움직이는 칸들이 같이 쓰는 도구.
// 같은 탭에서 소개를 이미 봤거나 "움직임 줄이기"를 켰으면 처음부터 다 보인 상태(still)로 시작해요.
import { useEffect, useRef, useState } from "react";

const SEEN_KEY = "mk-intro-seen";

export function introSeen() {
  if (matchMedia("(prefers-reduced-motion: reduce)").matches) return true;
  try {
    return sessionStorage.getItem(SEEN_KEY) === "1";
  } catch {
    return false; // 저장소를 막아 둔 브라우저
  }
}

export function markIntroSeen() {
  try {
    sessionStorage.setItem(SEEN_KEY, "1");
  } catch {}
}

export function useInView(threshold: number) {
  const ref = useRef(null);
  const [state, setState] = useState({ inView: false, still: false });

  useEffect(() => {
    if (introSeen()) {
      setState({ inView: true, still: true });
      return;
    }
    const io = new IntersectionObserver(
      (entries) => {
        if (!entries.some((e) => e.isIntersecting)) return;
        io.disconnect();
        setState({ inView: true, still: false });
      },
      { threshold },
    );
    io.observe(ref.current);
    return () => io.disconnect();
  }, [threshold]);

  return { ref, ...state };
}
