import { useLocation } from "@tanstack/react-router";
import type { ReactNode } from "react";

import { NavFrame } from "./NavFrame";

export function AppShell({ children }: { children: ReactNode }) {
  const pathname = useLocation({ select: (location) => location.pathname });

  // Modo foco (RF-004): a própria revisão escolhe a moldura (FocusFrame ou NavFrame).
  if (pathname === "/review") return children;
  return <NavFrame>{children}</NavFrame>;
}
