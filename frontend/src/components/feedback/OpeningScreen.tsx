import { useRouter } from "@tanstack/react-router";
import { createLucideIcon, RefreshCw, Server, WifiOff, X } from "lucide-react";
import { useCallback, useEffect, useState } from "react";

import { Logo } from "@/components/brand/Logo";
import { Button } from "@/components/ui/button";
import { chunkFailed } from "@/lib/preload-error";
import { reloadPage } from "@/lib/reload-page";

import { BalloonArt } from "./BalloonArt";

const SLOW_AFTER_MS = 4_000;
const ClockHands = createLucideIcon("clock-hands", [["path", { d: "M12 5v7l4 3", key: "hands" }]]);

// Na primeira tela a espera começou com a navegação, antes de o JavaScript chegar.
let firstWait = true;

/** Espera pela sessão. O desenho e os estilos são os da tela estática do `index.html`. */
export function OpeningScreen() {
  const [delay] = useState(() =>
    firstWait ? Math.max(0, SLOW_AFTER_MS - performance.now()) : SLOW_AFTER_MS,
  );
  const [slow, setSlow] = useState(false);

  useEffect(() => {
    const timer = setTimeout(() => {
      setSlow(true);
    }, delay);
    return () => {
      clearTimeout(timer);
      firstWait = false;
    };
  }, [delay]);

  return (
    <div className="opening">
      <Logo balloons decorative />
      <span className="opening-name">nexo</span>
      <div className="opening-dots" role="status" aria-label="Carregando">
        <span />
        <span />
        <span />
      </div>
      <p className="opening-text" aria-live="polite">
        {slow && "Está demorando mais que o normal. Ainda tentando…"}
      </p>
    </div>
  );
}

/** O app não abriu: sem internet, sem resposta da API ou com um arquivo que não carregou. */
export function OpeningError() {
  const router = useRouter();
  const offline = !navigator.onLine;

  const retry = useCallback(() => {
    // O navegador guarda a falha de um `import()`: só recarregando o arquivo é pedido de novo.
    if (chunkFailed()) reloadPage();
    else void router.invalidate();
  }, [router]);

  useEffect(() => {
    window.addEventListener("online", retry);
    return () => {
      window.removeEventListener("online", retry);
    };
  }, [retry]);

  return (
    <main className="bg-background relative flex min-h-dvh flex-col items-center justify-center px-6">
      <p className="font-heading text-primary absolute inset-x-0 top-7 text-center text-[1.625rem] leading-tight font-bold tracking-[-0.03em] lg:top-10">
        nexo
      </p>
      <div role="alert" className="flex w-full flex-col items-center gap-3 text-center">
        <BalloonArt
          icon={offline ? WifiOff : Server}
          badge={offline ? X : ClockHands}
          tone="muted"
          outline="stroke-background"
        />
        <h1 className="font-heading mt-1 text-2xl leading-tight font-bold text-balance lg:text-[1.75rem]">
          {offline ? "Você está sem internet" : "O Nexo não respondeu"}
        </h1>
        <p className="text-muted-foreground max-w-100 leading-[1.55] text-pretty">
          {offline
            ? "Assim que a conexão voltar, o Nexo abre sozinho. Suas revisões salvas continuam guardadas."
            : "Pode ser a sua conexão ou uma atualização em andamento. Espere alguns segundos e tente de novo."}
        </p>
        <Button size="lg" className="mt-3 w-full lg:w-auto" onClick={retry}>
          <RefreshCw aria-hidden="true" />
          Tentar de novo
        </Button>
      </div>
    </main>
  );
}
