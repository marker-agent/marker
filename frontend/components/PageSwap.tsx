"use client";
// 화면을 옮길 때: 새 화면이 준비될 때까지 있던 내용을 그대로 두고, 오래 걸릴 때만 회색 자리를 보여 줘요.
// (loading.tsx는 누르자마자 있던 내용을 지워서 화면이 깜빡여요)
import { createContext, useContext, useEffect, useState } from "react";
import Link, { useLinkStatus } from "next/link";
import Skeleton from "./Skeleton";

const SLOW_MS = 1000;

type Going = { href: string | null; setHref: React.Dispatch<React.SetStateAction<string | null>> };
const GoingContext = createContext<Going>({ href: null, setHref: () => {} });

/** 지금 옮겨 가는 중인 주소. 없으면 null */
export const useGoing = () => useContext(GoingContext).href;

export function PageSwapProvider({ children }: { children: React.ReactNode }) {
  const [href, setHref] = useState<string | null>(null);
  return <GoingContext value={{ href, setHref }}>{children}</GoingContext>;
}

export default function PageSwap({ children }: { children: React.ReactNode }) {
  const going = useGoing();
  const [slow, setSlow] = useState<string | null>(null);

  useEffect(() => {
    if (!going) return;
    const timer = setTimeout(() => setSlow(going), SLOW_MS);
    return () => {
      clearTimeout(timer);
      setSlow(null);
    };
  }, [going]);

  const waiting = going !== null && slow === going;
  return (
    <>
      {waiting && <Skeleton />}
      <div hidden={waiting} style={{ display: waiting ? "none" : "contents" }}>
        {children}
      </div>
    </>
  );
}

/** 링크가 옮겨 가는 중인지 알려 줘요. Link 안에 있어야 알 수 있어요 */
function Report({ href }: { href: string }) {
  const { pending } = useLinkStatus();
  const { setHref } = useContext(GoingContext);
  useEffect(() => {
    if (!pending) return;
    setHref(href);
    return () => setHref((now) => (now === href ? null : now));
  }, [pending, href, setHref]);
  return null;
}

/** (app) 화면들 안에서 쓰는 링크 */
export function PageLink({
  href,
  children,
  ...rest
}: Omit<React.ComponentProps<typeof Link>, "href"> & { href: string }) {
  return (
    <Link href={href} {...rest}>
      {children}
      <Report href={href} />
    </Link>
  );
}
