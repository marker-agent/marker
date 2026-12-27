// 화면 맨 위 줄: 왼쪽은 제목, 오른쪽은 버튼이나 링크. 높이가 늘 같아서 어느 메뉴를 눌러도 아래 흰 박스가 안 움직여요.
import ui from "./ui.module.css";

export default function PageHead({
  title,
  children,
}: {
  title: string;
  children?: React.ReactNode;
}) {
  return (
    <header className={ui.head}>
      <h1 className={ui.title} title={title}>
        {title}
      </h1>
      {children}
    </header>
  );
}
