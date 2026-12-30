import { Eye, EyeOff } from "lucide-react";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";

import { AUTH_FIELD_CLASS } from "./field-class";

interface PasswordFieldProps {
  value: string;
  onChange: (value: string) => void;
  autoComplete: "current-password" | "new-password";
  invalid?: boolean;
  error?: string | undefined;
  /** Orientação abaixo do campo; o erro toma o lugar dela. */
  help?: string | undefined;
}

export function PasswordField({
  value,
  onChange,
  autoComplete,
  invalid = false,
  error,
  help,
}: PasswordFieldProps) {
  const [shown, setShown] = useState(false);
  let describedBy: string | undefined;
  if (error) describedBy = "password-error";
  else if (help) describedBy = "password-help";
  return (
    <div className="flex flex-col gap-1.5">
      <Label htmlFor="password" className="leading-normal font-bold">
        Senha
      </Label>
      <div className="relative">
        <Input
          id="password"
          type={shown ? "text" : "password"}
          autoComplete={autoComplete}
          autoCapitalize="none"
          autoCorrect="off"
          spellCheck={false}
          required
          aria-invalid={invalid || error !== undefined}
          aria-describedby={describedBy}
          className={`${AUTH_FIELD_CLASS} pr-13 aria-invalid:border-2 aria-invalid:ring-0 aria-invalid:focus-visible:ring-3`}
          value={value}
          onChange={(event) => {
            onChange(event.target.value);
          }}
        />
        <Button
          type="button"
          variant="ghost"
          size="icon"
          className="text-muted-foreground absolute top-1 right-1"
          aria-label={shown ? "Esconder senha" : "Mostrar senha"}
          aria-pressed={shown}
          // Mantém o foco (e o teclado do celular) no campo.
          onMouseDown={(event) => {
            event.preventDefault();
          }}
          onClick={() => {
            setShown((current) => !current);
          }}
        >
          {shown ? (
            <EyeOff aria-hidden="true" className="size-5.5" />
          ) : (
            <Eye aria-hidden="true" className="size-5.5" />
          )}
        </Button>
      </div>
      {error && (
        <p id="password-error" role="alert" className="text-destructive text-sm">
          {error}
        </p>
      )}
      {!error && help && (
        <p id="password-help" className="text-muted-foreground text-[0.8125rem]">
          {help}
        </p>
      )}
    </div>
  );
}
