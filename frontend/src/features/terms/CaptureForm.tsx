import { useQuery } from "@tanstack/react-query";
import { Link, useNavigate } from "@tanstack/react-router";
import { ChevronDownIcon } from "lucide-react";
import { useRef, useState, type ReactNode, type SubmitEvent } from "react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import { Collapsible, CollapsibleContent, CollapsibleTrigger } from "@/components/ui/collapsible";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { savedInNotice } from "@/features/languages/languages";
import { languagesQueryOptions } from "@/features/languages/useLanguages";
import { preventImeEnter } from "@/lib/ime";
import { useIsDesktop } from "@/lib/useIsDesktop";
import { cn } from "@/lib/utils";

import { extractApiError, GENERIC_ERROR_MESSAGE, messageFor } from "./error-messages";
import { FooterBar } from "./FooterBar";
import { useCaptureTerm } from "./useCaptureTerm";

const EMPTY = { term: "", context_sentence: "", source_url: "", source_timestamp: "", notes: "" };
type Fields = typeof EMPTY;
type FieldName = keyof Fields;

function isFieldName(field: string | null | undefined): field is FieldName {
  return field != null && field in EMPTY;
}

/** Campos que ficam em "Mais detalhes". */
const DETAIL_FIELDS: readonly string[] = ["source_url", "source_timestamp", "notes"];

const orNull = (value: string) => (value.trim() === "" ? null : value);

export function CaptureForm({ initialTerm = "" }: { initialTerm?: string }) {
  const [fields, setFields] = useState<Fields>({ ...EMPTY, term: initialTerm });
  const termRef = useRef<HTMLInputElement>(null);
  const capture = useCaptureTerm();
  const navigate = useNavigate();
  const languages = useQuery(languagesQueryOptions()).data;
  const isDesktop = useIsDesktop();
  const [detailsOpen, setDetailsOpen] = useState(false);

  const apiError = extractApiError(capture.error);
  const fieldError = apiError && isFieldName(apiError.field) ? apiError.field : undefined;
  const generalError =
    capture.isError && !fieldError
      ? apiError
        ? messageFor(apiError)
        : GENERIC_ERROR_MESSAGE
      : undefined;

  function update(name: FieldName) {
    return (event: { target: { value: string } }) => {
      setFields((current) => ({ ...current, [name]: event.target.value }));
    };
  }

  function handleSubmit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    capture.mutate(
      {
        body: {
          term: fields.term,
          context_sentence: orNull(fields.context_sentence),
          source_url: orNull(fields.source_url),
          source_timestamp: orNull(fields.source_timestamp),
          notes: orNull(fields.notes),
        },
      },
      {
        onError: (error) => {
          const failed = extractApiError(error)?.field;
          if (failed && DETAIL_FIELDS.includes(failed)) setDetailsOpen(true);
        },
        onSuccess: (data) => {
          setFields(EMPTY);
          termRef.current?.focus();
          const notice = savedInNotice(data.language, languages);
          if (notice) toast.info(notice);
          if (data.created) {
            toast.success("Termo salvo.");
          } else {
            toast.info("Termo já existia; nova ocorrência adicionada.", {
              action: {
                label: "Ver termo",
                onClick: () => {
                  void navigate({ to: "/terms/$termId", params: { termId: data.term.id } });
                },
              },
            });
          }
        },
      },
    );
  }

  function field(name: FieldName, label: ReactNode, control: (props: FieldProps) => ReactNode) {
    const error = fieldError === name && apiError ? messageFor(apiError) : undefined;
    const errorId = `${name}-error`;
    return (
      <div className={cn("flex min-w-0 flex-col", isDesktop ? "gap-2" : "gap-1.5")}>
        <Label htmlFor={name} className={cn("font-bold", isDesktop && "text-[0.9375rem]")}>
          {label}
        </Label>
        {control({
          id: name,
          name,
          value: fields[name],
          onChange: update(name),
          "aria-invalid": error ? true : undefined,
          "aria-describedby": error ? errorId : undefined,
        })}
        {error && (
          <p id={errorId} className="text-destructive text-sm">
            {error}
          </p>
        )}
      </div>
    );
  }

  const sourceUrl = field("source_url", "Link da fonte", (props) => (
    <Input
      {...props}
      type="url"
      inputMode="url"
      maxLength={2048}
      autoComplete="off"
      placeholder="https://"
      className="h-12 md:text-base"
    />
  ));
  const timestamp = field("source_timestamp", "Minuto", (props) => (
    <Input
      {...props}
      placeholder="mm:ss"
      inputMode="text"
      autoComplete="off"
      className="h-12 md:text-base"
    />
  ));
  const notes = field("notes", "Notas", (props) => (
    <Textarea
      {...props}
      maxLength={2000}
      className={cn("leading-normal md:text-base", isDesktop ? "min-h-32" : "min-h-25")}
    />
  ));

  const submit = (
    <Button
      type="submit"
      size="lg"
      className={isDesktop ? "min-w-55 self-start" : "w-full"}
      disabled={capture.isPending}
    >
      {capture.isPending ? "Salvando…" : "Salvar termo"}
    </Button>
  );

  return (
    <form
      className={cn("flex flex-col", isDesktop ? "gap-4.5" : "gap-4")}
      onKeyDown={preventImeEnter}
      onSubmit={handleSubmit}
      noValidate
    >
      <div className={cn("flex", isDesktop ? "flex-wrap items-start gap-6" : "flex-col gap-4")}>
        <div className={cn("flex min-w-0 flex-col gap-4", isDesktop && "flex-[1.2_1_380px]")}>
          <div className="flex flex-col gap-1.5">
            {field("term", "Termo", (props) => (
              <Input
                {...props}
                ref={termRef}
                autoFocus
                required
                maxLength={200}
                autoCapitalize="none"
                autoCorrect="off"
                spellCheck={false}
                autoComplete="off"
                className={cn(
                  "border-primary border-2 font-semibold",
                  isDesktop
                    ? "h-14.5 text-[1.375rem] md:text-[1.375rem]"
                    : "h-13.5 text-xl md:text-xl",
                )}
              />
            ))}
            <Link
              to="/capture/portuguese"
              className={cn(
                "text-primary focus-visible:ring-ring/50 flex min-h-8 items-center self-start rounded-md font-semibold outline-none focus-visible:ring-3",
                isDesktop ? "text-[0.9375rem]" : "text-sm",
              )}
            >
              Não sabe escrever? Escreva em português
            </Link>
          </div>
          {field(
            "context_sentence",
            <span>
              Frase em que apareceu{" "}
              <span className="text-muted-foreground font-normal">(recomendado)</span>
            </span>,
            (props) => (
              <Textarea
                {...props}
                maxLength={1000}
                className={cn(
                  "leading-normal",
                  isDesktop
                    ? "min-h-32 text-[1.0625rem] md:text-[1.0625rem]"
                    : "min-h-25 md:text-base",
                )}
              />
            ),
          )}
        </div>

        {isDesktop ? (
          <section
            aria-labelledby="capture-details"
            className="bg-card flex min-w-0 flex-[1_1_320px] flex-col gap-4 rounded-xl border p-5"
          >
            <h2 id="capture-details" className="text-[0.9375rem] font-bold">
              Mais detalhes <span className="text-muted-foreground font-normal">(opcional)</span>
            </h2>
            <div className="grid grid-cols-[minmax(0,1fr)_110px] gap-3">
              {sourceUrl}
              {timestamp}
            </div>
            {notes}
          </section>
        ) : (
          <Collapsible open={detailsOpen} onOpenChange={setDetailsOpen}>
            <CollapsibleTrigger
              type="button"
              className="group focus-visible:ring-ring/50 flex min-h-12 w-full items-center justify-between gap-2 rounded-lg border border-dashed px-3.5 text-left text-[0.9375rem] outline-none focus-visible:ring-3"
            >
              <span>
                Mais detalhes <span className="text-muted-foreground">· fonte, minuto, notas</span>
              </span>
              <ChevronDownIcon
                aria-hidden="true"
                className="text-muted-foreground size-4.5 shrink-0 group-data-panel-open:rotate-180"
              />
            </CollapsibleTrigger>
            <CollapsibleContent className="flex flex-col gap-4 pt-4">
              {sourceUrl}
              {timestamp}
              {notes}
            </CollapsibleContent>
          </Collapsible>
        )}
      </div>
      {generalError && (
        <p role="alert" className="text-destructive text-sm">
          {generalError}
        </p>
      )}
      {isDesktop ? submit : <FooterBar>{submit}</FooterBar>}
    </form>
  );
}

interface FieldProps {
  id: string;
  name: string;
  value: string;
  onChange: (event: { target: { value: string } }) => void;
  "aria-invalid": true | undefined;
  "aria-describedby": string | undefined;
}
