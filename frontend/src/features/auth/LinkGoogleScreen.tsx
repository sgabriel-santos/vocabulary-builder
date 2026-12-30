import { useQueryClient } from "@tanstack/react-query";
import { Link, Navigate, useNavigate } from "@tanstack/react-router";
import { useState, type SubmitEvent } from "react";

import { $api, ApiError, isTransient, meQueryOptions } from "@/api/client";
import { ErrorState } from "@/components/feedback/ErrorState";
import { Notice } from "@/components/feedback/Notice";
import { OpeningScreen } from "@/components/feedback/OpeningScreen";
import { Button, buttonVariants } from "@/components/ui/button";
import { extractApiError } from "@/features/terms/error-messages";
import { preventImeEnter } from "@/lib/ime";

import { AuthFrame } from "./AuthFrame";
import { AuthTitle } from "./AuthTitle";
import { GoogleG } from "./GoogleG";
import { PasswordField } from "./PasswordField";

function FlowExpired() {
  return <Navigate to="/login" search={{ google: "failed" }} replace />;
}

function LinkGoogleForm({ email }: { email: string }) {
  const [password, setPassword] = useState("");
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const link = $api.useMutation("post", "/api/v1/auth/google/link", {
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: meQueryOptions().queryKey });
      await navigate({ to: "/", replace: true });
    },
  });

  const code = extractApiError(link.error)?.code;
  if (code === "account_suspended") {
    return <Navigate to="/login" search={{ google: "suspended" }} replace />;
  }
  if (code === "google_flow_expired") return <FlowExpired />;

  const status = link.error instanceof ApiError ? link.error.status : undefined;
  const rejected = status === 401;

  function handleSubmit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    link.mutate({ body: { password } });
  }

  return (
    <AuthFrame>
      <form className="flex flex-col gap-4.5" onKeyDown={preventImeEnter} onSubmit={handleSubmit}>
        <AuthTitle>Você já tem uma conta</AuthTitle>
        <p className="text-muted-foreground text-base">
          Digite sua senha do Nexo só desta vez. Depois, é só entrar com o Google.
        </p>
        <div className="bg-background flex items-center gap-3 rounded-lg px-3.5 py-3">
          <GoogleG />
          <div className="min-w-0">
            <p className="text-muted-foreground text-[0.8125rem]">Conta do Google</p>
            <p className="text-[0.9375rem] font-bold wrap-anywhere">{email}</p>
          </div>
        </div>
        {link.isError && !rejected && (
          <Notice
            tone="danger"
            {...(status === 429
              ? { title: "Muitas tentativas. Aguarde um minuto e tente de novo." }
              : { title: "Não foi possível entrar", description: "Tente de novo." })}
          />
        )}
        <PasswordField
          value={password}
          onChange={setPassword}
          autoComplete="current-password"
          error={rejected ? "Senha incorreta. Tente de novo." : undefined}
        />
        <div className="mt-1.5 flex flex-col gap-2">
          <Button type="submit" size="lg" className="w-full" disabled={link.isPending}>
            {link.isPending ? "Entrando…" : "Entrar"}
          </Button>
          <Link
            to="/login"
            className={buttonVariants({
              variant: "ghost",
              className:
                "text-primary hover:text-primary font-heading h-12 w-full text-base font-bold",
            })}
          >
            Voltar
          </Link>
        </div>
      </form>
    </AuthFrame>
  );
}

export function LinkGoogleScreen() {
  const pending = $api.useQuery("get", "/api/v1/auth/google/pending", undefined, {
    retry: false,
    // A identidade só muda numa ida nova ao Google, que recarrega a página.
    staleTime: Infinity,
    gcTime: 0,
  });

  if (pending.data) {
    return pending.data.step === "link" ? (
      <LinkGoogleForm email={pending.data.email} />
    ) : (
      <FlowExpired />
    );
  }
  if (pending.isPending) return <OpeningScreen />;
  if (!isTransient(pending.error)) return <FlowExpired />;
  return (
    <main className="bg-background flex min-h-dvh items-center justify-center px-6">
      <ErrorState what="esta página" onRetry={() => void pending.refetch()} />
    </main>
  );
}
