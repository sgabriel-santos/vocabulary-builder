import { createFileRoute, redirect } from "@tanstack/react-router";

import { meQueryOptions } from "@/api/client";
import { Logo } from "@/components/brand/Logo";
import { OpeningScreen } from "@/components/feedback/OpeningScreen";
import { LoginForm } from "@/features/auth/LoginForm";
import { isSafeRedirect } from "@/features/auth/safe-redirect";

interface LoginSearch {
  redirect?: string | undefined;
}

export const Route = createFileRoute("/login")({
  validateSearch: (search: Record<string, unknown>): LoginSearch => {
    const target = search.redirect;
    // `undefined` explícito: se a chave faltar, o router mantém o valor original da URL.
    return {
      redirect: typeof target === "string" && isSafeRedirect(target) ? target : undefined,
    };
  },
  beforeLoad: ({ context, search }) => {
    // Já autenticado: não mostra o login de novo.
    if (context.queryClient.getQueryData(meQueryOptions().queryKey)) {
      // eslint-disable-next-line @typescript-eslint/only-throw-error -- padrão do TanStack Router
      throw redirect({ href: search.redirect ?? "/" });
    }
  },
  component: LoginPage,
  // Sem isto, abrir direto aqui fica em branco enquanto o arquivo da rota não chega.
  pendingComponent: OpeningScreen,
  pendingMs: 0,
  pendingMinMs: 0,
});

function LoginPage() {
  const { redirect: target } = Route.useSearch();
  const navigate = Route.useNavigate();

  return (
    <main className="bg-primary flex min-h-dvh flex-col lg:flex-row">
      <div className="text-primary-foreground flex flex-1 flex-col items-center justify-center gap-1 px-5 py-10">
        <Logo decorative className="size-33 lg:size-55" />
        <p className="font-heading text-[2.75rem] leading-tight font-bold tracking-[-0.03em] lg:text-7xl">
          nexo
        </p>
        <p className="text-sm lg:text-lg">
          nexus · <span lang="ko">넥소</span>
        </p>
      </div>
      <div className="bg-card flex justify-center rounded-t-[1.75rem] px-5 pt-7 pb-[calc(2rem+env(safe-area-inset-bottom))] lg:flex-1 lg:items-center lg:rounded-none lg:py-10">
        <LoginForm onLoggedIn={() => void navigate({ href: target ?? "/" })} />
      </div>
    </main>
  );
}
