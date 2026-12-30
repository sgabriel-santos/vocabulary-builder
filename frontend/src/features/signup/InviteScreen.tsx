import { useQuery } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";

import { fetchClient, isUnauthorized } from "@/api/client";
import { ErrorState } from "@/components/feedback/ErrorState";
import { OpeningScreen } from "@/components/feedback/OpeningScreen";
import { buttonVariants } from "@/components/ui/button";
import { AuthFrame } from "@/features/auth/AuthFrame";
import { AuthTitle } from "@/features/auth/AuthTitle";
import { extractApiError } from "@/features/terms/error-messages";

import { SignupFlow, type SignupFlowProps } from "./SignupFlow";

async function isInviteValid(token: string, signal: AbortSignal): Promise<boolean> {
  try {
    await fetchClient.POST("/api/v1/invites/check", { body: { token }, signal });
    return true;
  } catch (error) {
    if (extractApiError(error)?.code === "invite_invalid") return false;
    throw error;
  }
}

async function hasSession(signal: AbortSignal): Promise<boolean> {
  try {
    await fetchClient.GET("/api/v1/auth/me", { signal });
    return true;
  } catch (error) {
    if (isUnauthorized(error)) return false;
    throw error;
  }
}

function ShortScreen({
  title,
  text,
  action,
}: {
  title: string;
  text: string;
  action: "in" | "up";
}) {
  return (
    <AuthFrame>
      <AuthTitle>{title}</AuthTitle>
      <p className="text-muted-foreground text-base">{text}</p>
      {action === "in" ? (
        <Link to="/" className={buttonVariants({ size: "lg", className: "mt-1.5 w-full" })}>
          Ir para o início
        </Link>
      ) : (
        <Link
          to="/login"
          className={buttonVariants({ variant: "outline", size: "lg", className: "mt-1.5 w-full" })}
        >
          Já tenho conta
        </Link>
      )}
    </AuthFrame>
  );
}

function InvalidInvite() {
  return (
    <ShortScreen
      title="Este convite não vale mais"
      text="Peça um novo a quem convidou você."
      action="up"
    />
  );
}

/** A página do convite (RF-002, RF-003). */
export function InviteScreen(props: Omit<SignupFlowProps, "invalidScreen">) {
  const { token } = props;
  // Uma resposta só, sem observar `me`: a sessão criada aqui não troca a tela no meio do caminho.
  const opening = useQuery({
    queryKey: ["invite-opening", token],
    queryFn: async ({ signal }) => {
      const [valid, signedIn] = await Promise.all([
        isInviteValid(token, signal),
        hasSession(signal),
      ]);
      if (!valid) return "invalid";
      return signedIn ? "signed-in" : "open";
    },
    retry: false,
    staleTime: Infinity,
    gcTime: 0,
  });

  if (opening.data === "invalid") return <InvalidInvite />;
  if (opening.data === "signed-in") {
    return (
      <ShortScreen
        title="Você já tem uma conta"
        text="Este convite é para quem ainda não usa o Nexo. O link continua valendo para outra pessoa."
        action="in"
      />
    );
  }
  if (opening.data === "open") {
    return <SignupFlow {...props} invalidScreen={<InvalidInvite />} />;
  }
  if (opening.isError) {
    return (
      <main className="bg-background flex min-h-dvh items-center justify-center px-6">
        <ErrorState what="esta página" onRetry={() => void opening.refetch()} />
      </main>
    );
  }
  return <OpeningScreen />;
}
