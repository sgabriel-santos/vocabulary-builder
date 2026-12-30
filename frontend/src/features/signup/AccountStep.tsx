import { Link } from "@tanstack/react-router";
import type { SubmitEvent } from "react";

import { Notice } from "@/components/feedback/Notice";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { AuthTitle } from "@/features/auth/AuthTitle";
import { AUTH_FIELD_CLASS } from "@/features/auth/field-class";
import { GoogleButton } from "@/features/auth/GoogleButton";
import { OrDivider } from "@/features/auth/OrDivider";
import { PasswordField } from "@/features/auth/PasswordField";
import { preventImeEnter } from "@/lib/ime";

export type EmailError = "taken" | "invalid";

const LINK_CLASS = "text-primary font-bold underline underline-offset-3";

interface AccountStepProps {
  email: string;
  onEmailChange: (value: string) => void;
  password: string;
  onPasswordChange: (value: string) => void;
  emailError: EmailError | undefined;
  passwordShort: boolean;
  notice: { title: string; description?: string } | undefined;
  checking: boolean;
  onSubmit: () => void;
  /** Ausente onde o botão do Google não funciona. */
  google: { waiting: boolean; onClick: () => void } | undefined;
}

/** Passo 1: "Criar conta". */
export function AccountStep(props: AccountStepProps) {
  const { emailError, google, notice } = props;

  function handleSubmit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    props.onSubmit();
  }

  return (
    <form className="flex flex-col gap-4.5" onKeyDown={preventImeEnter} onSubmit={handleSubmit}>
      <AuthTitle step={1}>Criar conta</AuthTitle>
      {notice && <Notice tone="danger" {...notice} />}
      {google && (
        <>
          <GoogleButton waiting={google.waiting} onClick={google.onClick} />
          <OrDivider label="ou com e-mail e senha" />
        </>
      )}
      <div className="flex flex-col gap-1.5">
        <Label htmlFor="email" className="leading-[1.3] font-bold">
          E-mail
        </Label>
        <Input
          id="email"
          type="email"
          autoComplete="username"
          required
          aria-invalid={emailError !== undefined}
          aria-describedby={emailError ? "email-error" : undefined}
          className={`${AUTH_FIELD_CLASS} aria-invalid:border-2 aria-invalid:ring-0 aria-invalid:focus-visible:ring-3`}
          value={props.email}
          onChange={(event) => {
            props.onEmailChange(event.target.value);
          }}
        />
        {emailError && (
          <p id="email-error" role="alert" className="text-destructive text-sm">
            {emailError === "invalid" ? (
              "Confira o e-mail."
            ) : (
              <>
                Este e-mail já tem uma conta.{" "}
                <Link to="/login" className={LINK_CLASS}>
                  Entrar
                </Link>
              </>
            )}
          </p>
        )}
      </div>
      <PasswordField
        value={props.password}
        onChange={props.onPasswordChange}
        autoComplete="new-password"
        help="8 caracteres ou mais."
        error={props.passwordShort ? "Use 8 caracteres ou mais." : undefined}
      />
      <Button type="submit" size="lg" className="mt-1.5 w-full" disabled={props.checking}>
        Continuar
      </Button>
      <p className="text-muted-foreground text-center text-sm">
        Já tem conta?{" "}
        <Link to="/login" className={`${LINK_CLASS} inline-block px-1 py-2.5`}>
          Entrar
        </Link>
      </p>
    </form>
  );
}
