import { Eye, EyeOff } from "lucide-react";
import { useState, type SubmitEvent } from "react";

import { ApiError } from "@/api/client";
import { Notice } from "@/components/feedback/Notice";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { extractApiError } from "@/features/terms/error-messages";

import { useLogin } from "./useLogin";
import { preventImeEnter } from "@/lib/ime";

interface LoginFormProps {
  onLoggedIn: () => void;
}

function errorNotice(error: unknown): { title: string; description?: string } {
  if (error instanceof ApiError && error.status === 401) {
    return { title: "E-mail ou senha inválidos", description: "Confira os dois e tente de novo." };
  }
  if (extractApiError(error)?.code === "account_suspended") {
    return { title: "Sua conta está suspensa", description: "Fale com quem convidou você." };
  }
  if (error instanceof ApiError && error.status === 429) {
    return { title: "Muitas tentativas. Aguarde um minuto e tente de novo." };
  }
  return { title: "Não foi possível entrar", description: "Tente de novo." };
}

const fieldClassName = "bg-background h-13 md:text-base";

export function LoginForm({ onLoggedIn }: LoginFormProps) {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const login = useLogin();
  const rejected = login.error instanceof ApiError && login.error.status === 401;

  function handleSubmit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    login.mutate({ body: { email, password } }, { onSuccess: onLoggedIn });
  }

  return (
    <form
      className="flex w-full max-w-95 flex-col gap-4.5"
      onKeyDown={preventImeEnter}
      onSubmit={handleSubmit}
    >
      <h1 className="font-heading text-2xl font-bold lg:text-[2rem]">Entrar</h1>
      {login.isError && <Notice tone="danger" {...errorNotice(login.error)} />}
      <div className="flex flex-col gap-1.5">
        <Label htmlFor="email" className="leading-normal font-bold">
          E-mail
        </Label>
        <Input
          id="email"
          type="email"
          autoComplete="username"
          required
          className={fieldClassName}
          value={email}
          onChange={(event) => {
            setEmail(event.target.value);
          }}
        />
      </div>
      <div className="flex flex-col gap-1.5">
        <Label htmlFor="password" className="leading-normal font-bold">
          Senha
        </Label>
        <div className="relative">
          <Input
            id="password"
            type={showPassword ? "text" : "password"}
            autoComplete="current-password"
            autoCapitalize="none"
            autoCorrect="off"
            spellCheck={false}
            required
            aria-invalid={rejected}
            className={`${fieldClassName} pr-13 aria-invalid:border-2 aria-invalid:ring-0 aria-invalid:focus-visible:ring-3`}
            value={password}
            onChange={(event) => {
              setPassword(event.target.value);
            }}
          />
          <Button
            type="button"
            variant="ghost"
            size="icon"
            className="text-muted-foreground absolute top-1 right-1"
            aria-label={showPassword ? "Esconder senha" : "Mostrar senha"}
            aria-pressed={showPassword}
            // Mantém o foco (e o teclado do celular) no campo.
            onMouseDown={(event) => {
              event.preventDefault();
            }}
            onClick={() => {
              setShowPassword((shown) => !shown);
            }}
          >
            {showPassword ? (
              <EyeOff aria-hidden="true" className="size-5.5" />
            ) : (
              <Eye aria-hidden="true" className="size-5.5" />
            )}
          </Button>
        </div>
      </div>
      <Button type="submit" size="lg" className="mt-1.5 w-full" disabled={login.isPending}>
        {login.isPending ? "Entrando…" : "Entrar"}
      </Button>
    </form>
  );
}
