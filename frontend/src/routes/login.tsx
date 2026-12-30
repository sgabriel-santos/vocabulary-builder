import { createFileRoute, redirect } from "@tanstack/react-router";

import { meQueryOptions } from "@/api/client";
import { OpeningScreen } from "@/components/feedback/OpeningScreen";
import { AuthFrame } from "@/features/auth/AuthFrame";
import { GOOGLE_RETURNS, type GoogleReturn } from "@/features/auth/google-return";
import { LoginForm } from "@/features/auth/LoginForm";
import { isSafeRedirect } from "@/features/auth/safe-redirect";

interface LoginSearch {
  redirect?: string | undefined;
  google?: GoogleReturn | undefined;
}

export const Route = createFileRoute("/login")({
  validateSearch: (search: Record<string, unknown>): LoginSearch => {
    const target = search.redirect;
    // `undefined` explícito: se a chave faltar, o router mantém o valor original da URL.
    return {
      redirect: typeof target === "string" && isSafeRedirect(target) ? target : undefined,
      google: GOOGLE_RETURNS.find((value) => value === search.google),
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
  const { redirect: target, google } = Route.useSearch();
  const navigate = Route.useNavigate();

  return (
    <AuthFrame>
      <LoginForm
        redirect={target}
        googleReturn={google}
        onLoggedIn={() => void navigate({ href: target ?? "/" })}
      />
    </AuthFrame>
  );
}
