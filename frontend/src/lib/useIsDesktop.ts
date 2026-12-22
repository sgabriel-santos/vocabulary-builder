import { useCallback, useSyncExternalStore } from "react";

function useMediaQuery(query: string): boolean {
  const subscribe = useCallback(
    (onChange: () => void) => {
      const media = window.matchMedia(query);
      media.addEventListener("change", onChange);
      return () => {
        media.removeEventListener("change", onChange);
      };
    },
    [query],
  );
  return useSyncExternalStore(subscribe, () => window.matchMedia(query).matches);
}

const DESKTOP_QUERY = "(min-width: 1024px)";

export const useIsDesktop = () => useMediaQuery(DESKTOP_QUERY);
/** Leitura única, para redirecionamentos feitos antes de montar a tela. */
export const isDesktopViewport = () => window.matchMedia(DESKTOP_QUERY).matches;
export const useIsWide = () => useMediaQuery("(min-width: 1280px)");
