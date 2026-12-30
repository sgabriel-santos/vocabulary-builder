import type { ParsedLocation } from "@tanstack/react-router";
import { useLayoutEffect } from "react";

type Place = Pick<ParsedLocation, "pathname" | "search">;

/** Posição no cadastro: conta, curso, interesses e a tela final. */
function stepOf({ pathname, search }: Place): number | undefined {
  const params = search as { step?: unknown; done?: unknown };
  if (pathname.startsWith("/invite/")) return params.step === 2 ? 2 : 1;
  if (pathname === "/welcome") return params.done === true ? 4 : 3;
  return undefined;
}

/** Tipo da View Transition (`index.css`); fora do cadastro, a troca de tela não tem movimento. */
export function signupTransition({
  fromLocation,
  toLocation,
}: {
  fromLocation?: Place | undefined;
  toLocation: Place;
}): string[] | false {
  const from = fromLocation && stepOf(fromLocation);
  const to = stepOf(toLocation);
  if (from === undefined || to === undefined || from === to) return false;
  if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return false;
  return [to > from ? "signup-next" : "signup-back"];
}

/** O passo novo começa do alto, mesmo com o anterior rolado até o botão. */
export function useStartAtTop(): void {
  useLayoutEffect(() => {
    window.scrollTo(0, 0);
  }, []);
}
