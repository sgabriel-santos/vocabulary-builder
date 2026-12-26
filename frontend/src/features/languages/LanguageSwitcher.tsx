import { useQuery } from "@tanstack/react-query";
import { ChevronDownIcon } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import { DiscardChangesDialog } from "@/features/settings/DiscardChangesDialog";
import { useUnsavedSettings } from "@/features/settings/unsaved-settings";
import { errorMessage } from "@/features/terms/error-messages";
import { cn } from "@/lib/utils";

import { AddLanguageDialog } from "./AddLanguageDialog";
import { Flag } from "./Flag";
import { languageName, type Language } from "./languages";
import { languagesQueryOptions, useSwitchLanguage } from "./useLanguages";

export function LanguageSwitcher({ menuSide = "bottom" }: { menuSide?: "top" | "bottom" }) {
  const languages = useQuery(languagesQueryOptions()).data;
  const switchLanguage = useSwitchLanguage();
  const [open, setOpen] = useState(false);
  const [adding, setAdding] = useState(false);
  const container = useRef<HTMLDivElement>(null);
  const unsaved = useUnsavedSettings();
  // Ação que troca o idioma ativo e, portanto, descartaria as configurações não salvas.
  const [pending, setPending] = useState<() => void>();

  useEffect(() => {
    if (!open) return;
    function close(event: MouseEvent | KeyboardEvent) {
      if (event instanceof KeyboardEvent) {
        if (event.key === "Escape") setOpen(false);
      } else if (!container.current?.contains(event.target as Node)) {
        setOpen(false);
      }
    }
    document.addEventListener("mousedown", close);
    document.addEventListener("keydown", close);
    return () => {
      document.removeEventListener("mousedown", close);
      document.removeEventListener("keydown", close);
    };
  }, [open]);

  if (!languages) return null;

  const { active } = languages;
  const activeName = languageName(active, languages);

  function guard(action: () => void) {
    if (unsaved) setPending(() => action);
    else action();
  }

  function switchTo(language: Language) {
    switchLanguage.mutate(
      { body: { language } },
      {
        onError: (error) => {
          toast.error(errorMessage(error));
        },
      },
    );
  }

  function choose(language: Language) {
    setOpen(false);
    if (language === active) return;
    guard(() => {
      switchTo(language);
    });
  }

  return (
    <div ref={container} className="relative">
      <Button
        variant="outline"
        size="sm"
        className="gap-1.5 rounded-full px-2.5"
        aria-haspopup="menu"
        aria-expanded={open}
        aria-label={`Idioma: ${activeName}`}
        onClick={() => {
          setOpen((current) => !current);
        }}
      >
        {/* `!`: o botão pequeno força 14px em todo SVG sem classe `size-`. */}
        <Flag language={active} className="h-4! w-6!" />
        <span>{activeName}</span>
        <ChevronDownIcon className="text-muted-foreground size-4" />
      </Button>
      {open && (
        <div
          role="menu"
          className={cn(
            "bg-popover text-popover-foreground ring-foreground/10 absolute z-20 min-w-56 rounded-lg p-1 shadow-md ring-1",
            menuSide === "top" ? "bottom-full left-0 mb-1" : "top-full right-0 mt-1",
          )}
        >
          {languages.studying.map((item) => (
            <button
              key={item.language}
              type="button"
              role="menuitemradio"
              aria-checked={item.language === languages.active}
              className="hover:bg-muted flex w-full items-center gap-2 rounded-md px-2 py-2 text-left text-sm aria-checked:font-medium"
              onClick={() => {
                choose(item.language);
              }}
            >
              <Flag language={item.language} />
              <span className="flex-1">{item.name}</span>
              {item.due_count > 0 && (
                <span
                  className="bg-primary text-primary-foreground rounded-full px-2 text-xs tabular-nums"
                  aria-label={`${String(item.due_count)} cartões para revisar hoje`}
                >
                  {item.due_count}
                </span>
              )}
            </button>
          ))}
          {languages.available.length > 0 && (
            <button
              type="button"
              role="menuitem"
              className="hover:bg-muted mt-1 w-full rounded-md border-t px-2 py-2 text-left text-sm"
              onClick={() => {
                setOpen(false);
                guard(() => {
                  setAdding(true);
                });
              }}
            >
              Estudar outro idioma
            </button>
          )}
        </div>
      )}
      <AddLanguageDialog open={adding} onOpenChange={setAdding} available={languages.available} />
      <DiscardChangesDialog
        open={pending !== undefined}
        onCancel={() => {
          setPending(undefined);
        }}
        onConfirm={() => {
          setPending(undefined);
          pending?.();
        }}
      />
    </div>
  );
}
