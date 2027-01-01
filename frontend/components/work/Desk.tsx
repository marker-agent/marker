"use client";
// 평가 화면 전체를 감싸는 틀: 왼쪽 기록 · 설정 창 · 사용법 창 · 봇 추가 창 · 잠깐 뜨는 말 · 단축키.
import { createContext, useContext, useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import type { Bot, JudgeRun } from "@/lib/api";
import AddBot from "./AddBot";
import Guide from "./Guide";
import { BASIC, keepLook, readLook, SIZES, wear, type Look } from "./look";
import Settings, { type Tab } from "./Settings";
import SideRuns from "./SideRuns";
import styles from "./Desk.module.css";

type Added = (bot: Bot) => void;
type Desk = {
  look: Look;
  setLook: (change: Partial<Look>) => void;
  openSettings: (tab?: Tab) => void;
  openGuide: () => void;
  /** 봇 추가 창. 추가하면 onAdded를 부르고, 없으면 그 봇으로 새 평가를 열어요 */
  openAddBot: (onAdded?: Added) => void;
  say: (text: string) => void;
};
const DeskContext = createContext<Desk>(null);
export const useDesk = () => useContext(DeskContext);

export default function Desk({
  className,
  runs,
  children,
}: {
  className: string;
  runs: JudgeRun[] | null;
  children: React.ReactNode;
}) {
  const router = useRouter();
  const [look, setLookState] = useState(BASIC);
  const [tab, setTab] = useState<Tab | null>(null);
  const [guide, setGuide] = useState(false);
  const [adding, setAdding] = useState<{ done?: Added } | null>(null);
  const [closed, setClosed] = useState(false);
  const [said, setSaid] = useState<{ text: string; at: number } | null>(null);
  const now = useRef(look);

  // 서버가 그린 화면과 달라지지 않게, 화면이 뜬 다음에 읽어요
  useEffect(() => {
    now.current = readLook();
    wear(now.current); // 로그인 화면에서 넘어오면 첫 스크립트가 안 돌아서 한 번 더 입혀요
    setLookState(now.current);
    // 좁은 화면에서는 기록이 결과를 밀어내서 접어 두고 시작해요
    setClosed(window.matchMedia("(max-width: 1100px)").matches);
  }, []);

  function setLook(change: Partial<Look>) {
    now.current = { ...now.current, ...change };
    keepLook(now.current);
    setLookState(now.current);
  }

  useEffect(() => {
    if (!said) return;
    const timer = setTimeout(() => setSaid(null), 2600);
    return () => clearTimeout(timer);
  }, [said]);

  // 단축키. 원문 위에서 Ctrl+휠은 PDF 확대라서, 그쪽에서 먼저 막아요 (SourcePane)
  useEffect(() => {
    function resize(way: 1 | -1 | 0) {
      const sizes = SIZES.map(([size]) => size as number);
      const at = sizes.indexOf(now.current.size) + way;
      setLook({
        size: way === 0 ? BASIC.size : sizes[Math.max(0, Math.min(sizes.length - 1, at))],
      });
    }
    function onKey(event: KeyboardEvent) {
      if (!event.ctrlKey && !event.metaKey) return;
      const key = event.key.toLowerCase();
      const run = event.shiftKey
        ? { o: () => router.push("/check"), "+": () => resize(1) }[key]
        : {
            b: () => setClosed((old) => !old),
            ",": () => setTab("화면"),
            "=": () => resize(1),
            "+": () => resize(1),
            "-": () => resize(-1),
            "0": () => resize(0),
          }[key];
      if (!run) return;
      event.preventDefault();
      run();
    }
    function onWheel(event: WheelEvent) {
      if (!event.ctrlKey || event.defaultPrevented) return;
      event.preventDefault();
      resize(event.deltaY < 0 ? 1 : -1);
    }
    // 파일을 받지 않는 화면에 놓으면 브라우저가 그 파일을 열면서 화면이 사라져요
    function noDrop(event: DragEvent) {
      if (event.defaultPrevented || !event.dataTransfer?.types.includes("Files")) return;
      event.preventDefault();
      event.dataTransfer.dropEffect = "none";
    }
    window.addEventListener("dragover", noDrop);
    window.addEventListener("drop", noDrop);
    window.addEventListener("keydown", onKey);
    window.addEventListener("wheel", onWheel, { passive: false });
    return () => {
      window.removeEventListener("dragover", noDrop);
      window.removeEventListener("drop", noDrop);
      window.removeEventListener("keydown", onKey);
      window.removeEventListener("wheel", onWheel);
    };
  }, [router]);

  const desk: Desk = {
    look,
    setLook,
    openSettings: (next = "화면") => setTab(next),
    openGuide: () => setGuide(true),
    openAddBot: (done) => setAdding({ done }),
    say: (text) => setSaid({ text, at: Date.now() }),
  };

  return (
    <DeskContext value={desk}>
      <div className={className}>
        {/* 키보드만 쓰면 왼쪽 기록을 모두 지나야 해서, 처음 Tab에서만 보이는 지름길을 둬요 */}
        <a href="#main" className={styles.skip}>
          본문으로 건너뛰기
        </a>
        <SideRuns runs={runs} closed={closed} onClosed={setClosed} />
        {children}
        {tab && <Settings tab={tab} onTab={setTab} onClose={() => setTab(null)} />}
        {guide && <Guide onClose={() => setGuide(false)} />}
        {adding && (
          <AddBot
            onClose={(bot) => {
              setAdding(null);
              if (!bot) return;
              router.refresh();
              setSaid({
                text: `${bot.name} ${bot.version} 봇을 목록에 넣어 뒀어요`,
                at: Date.now(),
              });
            }}
            onDone={(bot) => {
              setAdding(null);
              if (adding.done) adding.done(bot);
              else router.push(`/check?bot=${bot.botId}`);
              router.refresh();
            }}
          />
        )}
        <p role="status" className={styles.toast} key={said?.at}>
          {said?.text}
        </p>
      </div>
    </DeskContext>
  );
}
