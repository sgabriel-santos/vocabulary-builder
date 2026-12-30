import { useQueryClient } from "@tanstack/react-query";
import { Navigate, useNavigate, useRouter } from "@tanstack/react-router";
import { useRef, useState, type ReactNode } from "react";

import { $api, ApiError, isTransient } from "@/api/client";
import { ErrorState } from "@/components/feedback/ErrorState";
import { OpeningScreen } from "@/components/feedback/OpeningScreen";
import { AuthFrame } from "@/features/auth/AuthFrame";
import { useGoogleAvailable } from "@/features/auth/google-availability";
import { useGoogleStart } from "@/features/auth/useGoogleStart";
import type { CefrLevel, Language } from "@/features/languages/languages";
import { extractApiError } from "@/features/terms/error-messages";

import { AccountStep, type EmailError } from "./AccountStep";
import { CourseStep } from "./CourseStep";

// A mesma regra do servidor, que conta caracteres, não unidades UTF-16.
const MIN_PASSWORD_LENGTH = 8;

function isTooMany(error: unknown): boolean {
  return error instanceof ApiError && error.status === 429;
}

const TOO_MANY_ATTEMPTS = { title: "Muitas tentativas. Aguarde um minuto e tente de novo." };

const GOOGLE_FAILED = {
  title: "Não foi possível entrar com o Google",
  description: "Tente de novo ou use e-mail e senha.",
};

export interface SignupFlowProps {
  token: string;
  step: 2 | undefined;
  google: "ok" | "failed" | undefined;
  invalidScreen: ReactNode;
}

/** Passos 1 e 2: nada disto cria conta nem gasta o convite antes do "Criar conta" (RN-002). */
export function SignupFlow({ token, step, google, invalidScreen }: SignupFlowProps) {
  // E-mail e senha ficam só na memória da página (§5.3).
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [checked, setChecked] = useState(false);
  const [emailError, setEmailError] = useState<EmailError>();
  const [passwordShort, setPasswordShort] = useState(false);
  const [language, setLanguage] = useState<Language>("en");
  const [level, setLevel] = useState<CefrLevel>("A1");
  const [invalid, setInvalid] = useState(false);
  // O `isPending` só chega à tela depois: o segundo toque de um duplo toque passaria.
  const sending = useRef(false);
  const navigate = useNavigate();
  const router = useRouter();
  const queryClient = useQueryClient();
  const googleAvailable = useGoogleAvailable();
  const googleStart = useGoogleStart({ inviteToken: token });
  const fromGoogle = google === "ok";
  const pending = $api.useQuery("get", "/api/v1/auth/google/pending", undefined, {
    enabled: fromGoogle,
    retry: false,
    // A identidade só muda numa ida nova ao Google, que recarrega a página.
    staleTime: Infinity,
    gcTime: 0,
  });

  const show = (search: { step?: 2; google?: "failed" }, replace = false) =>
    navigate({ to: "/invite/$token", params: { token }, search, replace });

  const emailCheck = $api.useMutation("post", "/api/v1/signup/email-check");

  const created = {
    onSuccess: async () => {
      // Sobra de antes da conta (como o 401 de `me`) não vale para a sessão nova.
      queryClient.removeQueries({ type: "inactive" });
      // O zero de `/welcome` serve para abrir direto nela; aqui, com o passo 3 já carregado, a tela
      // de abertura piscaria no meio da troca.
      router.routesByPath["/welcome"].update({ pendingMs: 1_000 });
      await router.preloadRoute({ to: "/welcome" });
      await navigate({ to: "/welcome", replace: true });
    },
    onError: (error: unknown) => {
      sending.current = false;
      const code = extractApiError(error)?.code;
      if (code === "invite_invalid") setInvalid(true);
      else if (code === "google_flow_expired") void show({ google: "failed" }, true);
      else if (code === "email_taken") {
        setEmailError("taken");
        setChecked(false);
        if (pending.data) setEmail(pending.data.email);
        void show({}, true);
      } else if (code === "invalid_email" || code === "password_too_short") {
        if (code === "invalid_email") setEmailError("invalid");
        else setPasswordShort(true);
        setChecked(false);
        void show({}, true);
      }
    },
  };
  const signup = $api.useMutation("post", "/api/v1/signup", created);
  const googleSignup = $api.useMutation("post", "/api/v1/auth/google/signup", created);

  if (invalid || extractApiError(googleStart.error)?.code === "invite_invalid") {
    return invalidScreen;
  }

  if (fromGoogle) {
    // A conta do e-mail surgiu durante o cadastro: agora é caso de ligar.
    if (pending.data?.step === "link") return <Navigate to="/link-google" replace />;
    if (pending.isPending) return <OpeningScreen />;
    if (pending.isError && isTransient(pending.error)) {
      return (
        <main className="bg-background flex min-h-dvh items-center justify-center px-6">
          <ErrorState what="esta página" onRetry={() => void pending.refetch()} />
        </main>
      );
    }
  }
  const identity = fromGoogle && pending.data?.step === "signup" ? pending.data : undefined;
  const identityLost = fromGoogle && pending.isError;
  const onCourse = identity !== undefined || (step === 2 && checked);

  // Recarregou no passo 2, sem os dados do passo 1 nem identidade do Google.
  if (step === 2 && !onCourse) {
    return (
      <Navigate
        to="/invite/$token"
        params={{ token }}
        search={identityLost ? { google: "failed" } : {}}
        replace
      />
    );
  }

  /** Dado novo não foi conferido: descarta também a consulta em andamento, que é do valor antigo. */
  function discardCheck() {
    setChecked(false);
    emailCheck.reset();
  }

  function handleContinue() {
    googleStart.reset();
    signup.reset();
    googleSignup.reset();
    setEmailError(undefined);
    const short = Array.from(password).length < MIN_PASSWORD_LENGTH;
    setPasswordShort(short);
    // Consulta o e-mail mesmo com a senha curta, para os dois erros saírem juntos.
    emailCheck.mutate(
      { body: { invite_token: token, email } },
      {
        onSuccess: () => {
          if (short) return;
          setChecked(true);
          void show({ step: 2 });
        },
        onError: (error) => {
          const code = extractApiError(error)?.code;
          if (code === "invite_invalid") setInvalid(true);
          else if (code === "email_taken") setEmailError("taken");
          else if (code === "invalid_email") setEmailError("invalid");
        },
      },
    );
  }

  function handleCreate() {
    if (sending.current) return;
    sending.current = true;
    const course = {
      language,
      cefr_level: level,
      time_zone: Intl.DateTimeFormat().resolvedOptions().timeZone || null,
    };
    if (identity) googleSignup.mutate({ body: course });
    else signup.mutate({ body: { invite_token: token, email, password, ...course } });
  }

  let notice: { title: string; description?: string } | undefined;
  if (onCourse) {
    const error = signup.error ?? googleSignup.error;
    const code = extractApiError(error)?.code;
    if (isTooMany(error)) notice = TOO_MANY_ATTEMPTS;
    // Os outros códigos tiram a pessoa deste passo.
    else if (
      error &&
      ![
        "invite_invalid",
        "google_flow_expired",
        "email_taken",
        "invalid_email",
        "password_too_short",
      ].includes(code ?? "")
    )
      notice = { title: "Não foi possível criar a conta", description: "Tente de novo." };
  } else {
    const error = emailCheck.error;
    const code = extractApiError(error)?.code;
    if (isTooMany(error) || isTooMany(googleStart.error)) notice = TOO_MANY_ATTEMPTS;
    else if (error && code !== "email_taken" && code !== "invalid_email")
      notice = { title: "Não foi possível continuar", description: "Tente de novo." };
    else if (googleStart.error || google === "failed" || identityLost) notice = GOOGLE_FAILED;
  }

  return (
    <AuthFrame variant="steps">
      {onCourse ? (
        <CourseStep
          language={language}
          onLanguageChange={setLanguage}
          level={level}
          onLevelChange={setLevel}
          notice={notice}
          creating={
            signup.isPending || signup.isSuccess || googleSignup.isPending || googleSignup.isSuccess
          }
          onSubmit={handleCreate}
        />
      ) : (
        <AccountStep
          email={email}
          onEmailChange={(value) => {
            setEmail(value);
            setEmailError(undefined);
            discardCheck();
          }}
          password={password}
          onPasswordChange={(value) => {
            setPassword(value);
            setPasswordShort(false);
            discardCheck();
          }}
          emailError={emailError}
          passwordShort={passwordShort}
          notice={notice}
          checking={emailCheck.isPending}
          onSubmit={handleContinue}
          google={
            googleAvailable
              ? {
                  waiting: googleStart.waiting,
                  onClick: () => {
                    emailCheck.reset();
                    googleStart.start();
                  },
                }
              : undefined
          }
        />
      )}
    </AuthFrame>
  );
}
