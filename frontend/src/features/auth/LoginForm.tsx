import { useState, type SubmitEvent } from "react";

import { ApiError } from "@/api/client";
import { Notice } from "@/components/feedback/Notice";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { extractApiError } from "@/features/terms/error-messages";
import { preventImeEnter } from "@/lib/ime";

import { AuthTitle } from "./AuthTitle";
import { AUTH_FIELD_CLASS } from "./field-class";
import { useGoogleAvailable } from "./google-availability";
import type { GoogleReturn } from "./google-return";
import { GoogleButton } from "./GoogleButton";
import { OrDivider } from "./OrDivider";
import { PasswordField } from "./PasswordField";
import { useGoogleStart } from "./useGoogleStart";
import { useLogin } from "./useLogin";

interface LoginFormProps {
  onLoggedIn: () => void;
  /** Para onde o Google devolve quem entrar por ele. */
  redirect?: string | undefined;
  googleReturn?: GoogleReturn | undefined;
}

interface NoticeContent {
  tone: "danger" | "info";
  title: string;
  description?: string;
}

const TOO_MANY_ATTEMPTS: NoticeContent = {
  tone: "danger",
  title: "Muitas tentativas. Aguarde um minuto e tente de novo.",
};

const SUSPENDED: NoticeContent = {
  tone: "danger",
  title: "Sua conta está suspensa",
  description: "Fale com quem convidou você.",
};

const GOOGLE_NOTICES: Record<GoogleReturn, NoticeContent> = {
  failed: {
    tone: "danger",
    title: "Não foi possível entrar com o Google",
    description: "Tente de novo ou use sua senha.",
  },
  suspended: SUSPENDED,
  no_invite: {
    tone: "info",
    title: "Peça um convite para criar sua conta",
    description: "O Nexo está em beta, só para convidados.",
  },
};

function loginNotice(error: unknown): NoticeContent {
  if (error instanceof ApiError && error.status === 401) {
    return {
      tone: "danger",
      title: "E-mail ou senha inválidos",
      description: "Confira os dois e tente de novo.",
    };
  }
  if (extractApiError(error)?.code === "account_suspended") return SUSPENDED;
  if (error instanceof ApiError && error.status === 429) return TOO_MANY_ATTEMPTS;
  return { tone: "danger", title: "Não foi possível entrar", description: "Tente de novo." };
}

function googleStartNotice(error: unknown): NoticeContent {
  if (error instanceof ApiError && error.status === 429) return TOO_MANY_ATTEMPTS;
  return GOOGLE_NOTICES.failed;
}

export function LoginForm({ onLoggedIn, redirect, googleReturn }: LoginFormProps) {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const login = useLogin();
  const googleAvailable = useGoogleAvailable();
  const google = useGoogleStart({ returnTo: redirect });
  const rejected = login.error instanceof ApiError && login.error.status === 401;

  let notice: NoticeContent | undefined;
  if (login.isError) notice = loginNotice(login.error);
  else if (google.error) notice = googleStartNotice(google.error);
  else if (googleReturn) notice = GOOGLE_NOTICES[googleReturn];

  function handleSubmit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    google.reset();
    login.mutate({ body: { email, password } }, { onSuccess: onLoggedIn });
  }

  return (
    <form className="flex flex-col gap-4.5" onKeyDown={preventImeEnter} onSubmit={handleSubmit}>
      <AuthTitle>Entrar</AuthTitle>
      {notice && <Notice {...notice} />}
      <div className="flex flex-col gap-1.5">
        <Label htmlFor="email" className="leading-normal font-bold">
          E-mail
        </Label>
        <Input
          id="email"
          type="email"
          autoComplete="username"
          required
          className={AUTH_FIELD_CLASS}
          value={email}
          onChange={(event) => {
            setEmail(event.target.value);
          }}
        />
      </div>
      <PasswordField
        value={password}
        onChange={setPassword}
        autoComplete="current-password"
        invalid={rejected}
      />
      <Button type="submit" size="lg" className="mt-1.5 w-full" disabled={login.isPending}>
        {login.isPending ? "Entrando…" : "Entrar"}
      </Button>
      {googleAvailable && (
        <>
          <OrDivider />
          <GoogleButton
            waiting={google.waiting}
            onClick={() => {
              login.reset();
              google.start();
            }}
          />
        </>
      )}
      {/* O aviso de quem não tem convite já diz a mesma frase. */}
      {notice !== GOOGLE_NOTICES.no_invite && (
        <p className="text-muted-foreground text-center text-sm">
          O Nexo está em beta, só para convidados.
        </p>
      )}
    </form>
  );
}
