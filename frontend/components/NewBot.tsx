"use client";
// 내 봇과 새 검사의 "+ 봇 등록": 화면을 옮기지 않고 창에서 등록해요. 등록하면 목록을 새로 불러와요.
import { useRef, useState } from "react";
import { useRouter } from "next/navigation";
import type { Bot } from "@/lib/api";
import Modal from "./Modal";
import NewBotForm from "./NewBotForm";
import ui from "./ui.module.css";

type Props = {
  plain?: boolean; // 새 검사 안에서는 테두리 없는 글자 버튼
  onAdded?: (bot: Bot) => void;
};

export default function NewBot({ plain, onAdded }: Props) {
  const router = useRouter();
  const dialog = useRef<HTMLDialogElement>(null);
  const [added, setAdded] = useState<Bot | null>(null);
  const [round, setRound] = useState(0); // 등록을 마칠 때마다 빈 칸으로 새로 시작해요

  return (
    <div className={ui.actions}>
      <p role="status" className={ui.done}>
        {added && `등록했어요: ${added.name} ${added.version}`}
      </p>
      <button
        type="button"
        className={plain ? ui.go : ui.btnDark}
        onClick={() => {
          setAdded(null);
          dialog.current?.showModal();
          dialog.current?.querySelector("input")?.focus(); // 닫기 단추 말고 첫 칸부터
        }}
      >
        + 봇 등록
      </button>
      {/* 닫아도 적던 내용은 남아 있어요 */}
      <Modal
        ref={dialog}
        title="봇 등록"
        size="form"
        closeOnOutside={false}
        // 연결 확인만 하고 닫아도 봇은 등록돼 있어서, 닫을 때 목록을 새로 불러와요
        onClose={() => router.refresh()}
      >
        <NewBotForm
          key={round}
          onDone={(bot) => {
            setAdded(bot);
            onAdded?.(bot);
            setRound(round + 1);
            dialog.current?.close();
          }}
        />
      </Modal>
    </div>
  );
}
