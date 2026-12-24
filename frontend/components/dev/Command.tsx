// 명령 한 줄 + 복사 버튼
import CopyButton from "./CopyButton";
import styles from "./dev.module.css";

type Props = { text: string; label: string; prompt?: string; strong?: boolean };

export default function Command({ text, label, prompt = "$", strong }: Props) {
  return (
    <div className={strong ? styles.commandStrong : styles.command}>
      <code>
        <span aria-hidden="true">{prompt} </span>
        {text}
      </code>
      <CopyButton text={text} label={label} />
    </div>
  );
}
