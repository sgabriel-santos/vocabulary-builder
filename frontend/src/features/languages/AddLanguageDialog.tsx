import { useState, type SubmitEvent } from "react";

import {
  AlertDialog,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from "@/components/ui/alert-dialog";
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import { errorMessage } from "@/features/terms/error-messages";

import { CEFR_LEVELS, type CefrLevel, type LanguagesOut } from "./languages";
import { useAddLanguage } from "./useLanguages";
import { preventImeEnter } from "@/lib/ime";

const selectClass =
  "border-input bg-background h-9 w-full rounded-lg border px-2 text-sm outline-none focus-visible:ring-2 focus-visible:ring-ring";

interface AddLanguageDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  available: LanguagesOut["available"];
}

export function AddLanguageDialog({ open, onOpenChange, available }: AddLanguageDialogProps) {
  const [chosen, setChosen] = useState<string>("");
  const [level, setLevel] = useState<CefrLevel>("A1");
  const add = useAddLanguage();

  const language = available.find((item) => item.language === chosen) ?? available[0];

  function handleSubmit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!language) return;
    add.mutate(
      { body: { language: language.language, cefr_level: level } },
      {
        onSuccess: () => {
          onOpenChange(false);
          setLevel("A1");
        },
      },
    );
  }

  return (
    <AlertDialog
      open={open}
      onOpenChange={(next) => {
        if (!next) add.reset();
        onOpenChange(next);
      }}
    >
      <AlertDialogContent>
        <form className="grid gap-4" onKeyDown={preventImeEnter} onSubmit={handleSubmit}>
          <AlertDialogHeader>
            <AlertDialogTitle>Estudar outro idioma</AlertDialogTitle>
          </AlertDialogHeader>
          {available.length > 1 && (
            <div className="space-y-2">
              <Label htmlFor="add-language">Idioma</Label>
              <select
                id="add-language"
                className={selectClass}
                value={language?.language ?? ""}
                onChange={(event) => {
                  setChosen(event.target.value);
                }}
              >
                {available.map((item) => (
                  <option key={item.language} value={item.language}>
                    {item.name}
                  </option>
                ))}
              </select>
            </div>
          )}
          <div className="space-y-2">
            <Label htmlFor="add-language-level">
              Nível em {(language?.name ?? "").toLocaleLowerCase("pt-BR")}
            </Label>
            <select
              id="add-language-level"
              className={selectClass}
              value={level}
              onChange={(event) => {
                setLevel(event.target.value as CefrLevel);
              }}
            >
              {CEFR_LEVELS.map((item) => (
                <option key={item} value={item}>
                  {item}
                </option>
              ))}
            </select>
          </div>
          {add.isError && (
            <p role="alert" className="text-destructive text-sm">
              {errorMessage(add.error)}
            </p>
          )}
          <AlertDialogFooter>
            <AlertDialogCancel disabled={add.isPending}>Cancelar</AlertDialogCancel>
            <Button type="submit" disabled={add.isPending || !language}>
              {add.isPending ? "Adicionando…" : "Começar"}
            </Button>
          </AlertDialogFooter>
        </form>
      </AlertDialogContent>
    </AlertDialog>
  );
}
