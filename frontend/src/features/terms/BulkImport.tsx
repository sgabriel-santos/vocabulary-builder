import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { ListIcon, TriangleAlertIcon, UploadIcon } from "lucide-react";
import { useEffect, useState, type ReactNode } from "react";

import { $api } from "@/api/client";
import type { components } from "@/api/schema";
import { BalloonArt } from "@/components/feedback/BalloonArt";
import { Button, buttonVariants } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { type Language, savedInNotice } from "@/features/languages/languages";
import { languagesQueryOptions } from "@/features/languages/useLanguages";
import { useIsDesktop } from "@/lib/useIsDesktop";
import { cn } from "@/lib/utils";

import { extractApiError, messageFor } from "./error-messages";
import { FooterBar } from "./FooterBar";
import { invalidateTerms } from "./useTermMutations";

type BulkLine = components["schemas"]["BulkLineResponse"];
type BulkBody = components["schemas"]["BulkRequest"];
type Preview = components["schemas"]["BulkPreviewResponse"];

const IMPORT_FAILED_MESSAGE = "Não foi possível importar. Nenhum termo foi salvo; tente novamente.";
const PREVIEW_FAILED_MESSAGE = "Não foi possível gerar a prévia.";
const MAX_LINES = 1000;
const PREVIEW_DELAY_MS = 500;

const EXAMPLES: Record<Language, string[]> = {
  en: [
    "count on | You can always count on her.",
    "give up",
    "break the ice | His joke broke the ice.",
  ],
  ko: ["약속 | 오늘 친구랑 약속이 있어요.", "맛있다", "보고 싶다 | 가족이 보고 싶어요."],
};

const CHIP = "self-start rounded-full px-2 py-0.5 text-xs font-bold whitespace-nowrap";
const CHIP_NEW = "bg-success-soft text-success-text";
const CHIP_EXISTING = "bg-muted text-muted-foreground";
const CHIP_INVALID = "bg-danger-soft text-danger-text";

const STATUS_CHIP = {
  new: { label: "Novo", className: CHIP_NEW },
  existing: { label: "Já existe", className: CHIP_EXISTING },
  invalid: { label: "Inválida", className: CHIP_INVALID },
} as const;

// Botão indisponível em cinza, sem a sombra (quadro ImportarErro).
const ACTION_CLASS =
  "disabled:bg-muted disabled:text-muted-foreground w-full disabled:opacity-100 disabled:shadow-none";

/** Linhas não vazias, contadas como em `parse_bulk_text`. */
function countLines(text: string): number {
  return text.split(/\r\n|[\n\r\u2028\u2029]/).filter((line) => line.trim() !== "").length;
}

function plural(count: number, one: string, many: string): string {
  return `${count.toLocaleString("pt-BR")} ${count === 1 ? one : many}`;
}

export function BulkImport() {
  const [text, setText] = useState("");
  const [sourceUrl, setSourceUrl] = useState("");
  // O pedido de prévia em vigor; qualquer mudança no texto ou no link o descarta.
  const [requested, setRequested] = useState<BulkBody | null>(null);
  const isDesktop = useIsDesktop();
  const queryClient = useQueryClient();
  const languages = useQuery(languagesQueryOptions()).data;

  const lineCount = countLines(text);
  const overLimit = lineCount > MAX_LINES;
  const canPreview = lineCount > 0 && !overLimit;

  // A chave da query é o corpo do pedido: trocar de chave cancela o pedido em curso e uma
  // resposta antiga nunca vale para o texto atual.
  const preview = $api.useQuery(
    "post",
    "/api/v1/terms/bulk/preview",
    { body: requested ?? { text: "", source_url: null } },
    { enabled: requested !== null, retry: false, gcTime: 0, staleTime: Infinity },
  );
  const confirm = $api.useMutation("post", "/api/v1/terms/bulk", {
    onSuccess: () => invalidateTerms(queryClient),
  });

  useEffect(() => {
    if (!isDesktop || !canPreview) return;
    const timer = setTimeout(() => {
      setRequested({ text, source_url: sourceUrl.trim() || null });
    }, PREVIEW_DELAY_MS);
    return () => {
      clearTimeout(timer);
    };
  }, [isDesktop, canPreview, text, sourceUrl]);

  function discardPreview() {
    setRequested(null);
    confirm.reset();
  }

  function reset() {
    setText("");
    setSourceUrl("");
    discardPreview();
  }

  if (confirm.data) {
    const summary = confirm.data;
    const notice = savedInNotice(summary.language, languages);
    return (
      <div className="space-y-4">
        <p role="status">
          {summary.terms_created} termos criados, {summary.occurrences_added} ocorrências
          adicionadas a termos existentes, {summary.lines_ignored} linhas ignoradas.
        </p>
        {notice && <p>{notice}</p>}
        <div className="flex gap-2">
          <Link to="/terms" className={buttonVariants()}>
            Ver lista
          </Link>
          <Button variant="outline" onClick={reset}>
            Importar outra lista
          </Button>
        </div>
      </div>
    );
  }

  // Com erro, o React Query mantém a resposta anterior (ex.: de antes da troca de idioma).
  const result = requested === null || preview.isError ? undefined : preview.data;
  const loading = requested !== null && preview.isFetching;
  const failure = requested !== null && preview.isError ? preview.error : null;
  const apiError = extractApiError(failure);
  const linesError = overLimit
    ? `São ${lineCount.toLocaleString("pt-BR")} linhas e o limite é ${MAX_LINES.toLocaleString("pt-BR")}. Divida a lista em partes.`
    : apiError?.field === "text"
      ? messageFor(apiError)
      : undefined;
  const linkError = apiError?.field === "source_url" ? messageFor(apiError) : undefined;
  const generalError =
    failure && apiError?.field !== "text" && apiError?.field !== "source_url"
      ? PREVIEW_FAILED_MESSAGE
      : undefined;
  const validCount = result ? result.totals.new + result.totals.existing : 0;
  const busy = loading || confirm.isPending;

  function requestPreview() {
    confirm.reset();
    if (preview.isError && requested !== null) void preview.refetch();
    else setRequested({ text, source_url: sourceUrl.trim() || null });
  }

  const importButton = (
    <Button
      size="lg"
      className={ACTION_CLASS}
      disabled={busy || validCount === 0}
      onClick={() => {
        // Envia o mesmo corpo que gerou a prévia.
        if (requested) confirm.mutate({ body: requested });
      }}
    >
      {confirm.isPending
        ? "Importando…"
        : result && result.totals.new > 0
          ? `Importar ${plural(result.totals.new, "termo", "termos")}`
          : "Importar"}
    </Button>
  );

  const errorBlock = generalError && (
    <div className="flex flex-wrap items-center gap-2">
      <p role="alert" className="text-destructive text-sm font-semibold">
        {generalError}
      </p>
      <Button variant="outline" size="sm" onClick={requestPreview}>
        Tentar de novo
      </Button>
    </div>
  );

  const confirmApiError = extractApiError(confirm.error);
  const confirmError = confirm.isError && (
    <p role="alert" className="text-destructive text-sm">
      {confirmApiError ? messageFor(confirmApiError) : IMPORT_FAILED_MESSAGE}
    </p>
  );

  return (
    <div className="flex flex-col gap-4">
      <div className={cn("flex", isDesktop ? "flex-wrap items-stretch gap-5" : "flex-col gap-4")}>
        <div
          className={cn("flex min-w-0 flex-col", isDesktop ? "flex-[1_1_340px] gap-3.5" : "gap-4")}
        >
          <div className="flex flex-col gap-1.5">
            <Label htmlFor="bulk-text" className="font-bold">
              Termos, um por linha
            </Label>
            <Textarea
              id="bulk-text"
              aria-describedby={linesError ? "bulk-text-error bulk-text-help" : "bulk-text-help"}
              aria-invalid={linesError ? true : undefined}
              value={text}
              placeholder={languages && ["Exemplos:", ...EXAMPLES[languages.active]].join("\n")}
              autoCapitalize="none"
              autoCorrect="off"
              spellCheck={false}
              disabled={confirm.isPending}
              className={cn(
                "text-[0.9375rem] leading-[1.6] aria-invalid:border-2 aria-invalid:ring-0 md:text-[0.9375rem]",
                // Altura fixa: uma lista longa rola dentro do campo em vez de esticar a página.
                "field-sizing-fixed",
                isDesktop ? "h-84" : "h-60",
              )}
              onChange={(event) => {
                setText(event.target.value);
                discardPreview();
              }}
            />
            {linesError && <FieldError id="bulk-text-error">{linesError}</FieldError>}
            <p
              id="bulk-text-help"
              className="text-muted-foreground text-[0.8125rem] leading-normal"
            >
              Use <b className="text-foreground">termo | frase</b> para incluir a frase em que o
              termo apareceu.
            </p>
          </div>
          <div className="flex flex-col gap-1.5">
            <Label htmlFor="bulk-source-url" className="font-bold">
              <span>
                Link de origem{" "}
                <span className="text-muted-foreground font-normal">
                  (opcional, vale para todos)
                </span>
              </span>
            </Label>
            <Input
              id="bulk-source-url"
              type="url"
              inputMode="url"
              maxLength={2048}
              autoComplete="off"
              placeholder="https://youtube.com/..."
              aria-describedby={linkError ? "bulk-source-url-error" : undefined}
              aria-invalid={linkError ? true : undefined}
              value={sourceUrl}
              disabled={confirm.isPending}
              className={cn("md:text-base", isDesktop ? "h-11.5" : "h-12")}
              onChange={(event) => {
                setSourceUrl(event.target.value);
                discardPreview();
              }}
            />
            {linkError && <FieldError id="bulk-source-url-error">{linkError}</FieldError>}
          </div>
          {!isDesktop && errorBlock}
        </div>

        {isDesktop && !result && (
          <section
            aria-label="Prévia da importação"
            className="flex min-w-0 flex-[1_1_340px] flex-col gap-3.5"
          >
            <h2 className="text-sm font-bold">Prévia</h2>
            <div className="flex min-h-75 flex-col items-center justify-center gap-2.5 rounded-xl border-2 border-dashed border-[#C9C5DE] p-6 text-center">
              <BalloonArt
                icon={ListIcon}
                badge={UploadIcon}
                tone="muted"
                className="size-30 lg:size-30"
              />
              <div className="text-muted-foreground max-w-70 text-[0.9375rem] leading-normal">
                {generalError
                  ? errorBlock
                  : loading
                    ? "Gerando prévia…"
                    : overLimit
                      ? `A prévia aparece aqui quando a lista tiver até ${MAX_LINES.toLocaleString("pt-BR")} linhas.`
                      : "A prévia aparece aqui."}
              </div>
            </div>
            {confirmError}
            {importButton}
          </section>
        )}
        {result && (
          <section
            aria-label="Prévia da importação"
            className={cn(
              "bg-card flex min-w-0 flex-col rounded-xl border",
              isDesktop && "flex-[1_1_340px]",
            )}
          >
            <PreviewHeader totals={result.totals} />
            <div className="flex-1">
              <PreviewLines preview={result} typedUrl={requested?.source_url} />
              {validCount === 0 && (
                <p className="text-muted-foreground p-3.5 text-sm">
                  Nenhuma linha válida para importar.
                </p>
              )}
            </div>
            {(isDesktop || confirm.isError) && (
              <div className="flex flex-col gap-2 border-t p-3.5">
                {confirmError}
                {isDesktop && importButton}
              </div>
            )}
          </section>
        )}
      </div>
      {!isDesktop && (
        <FooterBar>
          {result ? (
            importButton
          ) : (
            <Button
              size="lg"
              className={ACTION_CLASS}
              disabled={busy || !canPreview}
              onClick={requestPreview}
            >
              {loading
                ? "Gerando prévia…"
                : canPreview
                  ? `Pré-visualizar ${plural(lineCount, "termo", "termos")}`
                  : "Pré-visualizar"}
            </Button>
          )}
        </FooterBar>
      )}
    </div>
  );
}

function FieldError({ id, children }: { id: string; children: ReactNode }) {
  return (
    <p
      id={id}
      role="alert"
      className="text-danger-text flex items-start gap-1.5 text-sm leading-[1.45] font-semibold"
    >
      <TriangleAlertIcon aria-hidden="true" className="size-4.5 shrink-0" />
      {children}
    </p>
  );
}

function PreviewHeader({ totals }: { totals: Preview["totals"] }) {
  return (
    <div className="flex flex-wrap items-center gap-2 border-b p-3.5">
      <h2 className="text-[0.9375rem] font-bold">Prévia</h2>
      <p className="ml-auto flex flex-wrap gap-1.5">
        <span className={cn(CHIP, CHIP_NEW)}>{plural(totals.new, "novo", "novos")}</span>
        <span className={cn(CHIP, CHIP_EXISTING)}>
          {plural(totals.existing, "já existe", "já existem")}
        </span>
        <span className={cn(CHIP, CHIP_INVALID)}>
          {plural(totals.invalid, "inválida", "inválidas")}
        </span>
      </p>
    </div>
  );
}

function PreviewLines({
  preview,
  typedUrl,
}: {
  preview: Preview;
  typedUrl: string | null | undefined;
}) {
  return (
    <>
      {/* Só aparece quando o link salvo difere do digitado (o minuto é descartado). */}
      {preview.source_url && preview.source_url !== typedUrl && (
        <p className="border-b px-3.5 py-2.5 text-[0.8125rem] break-all">
          Origem:{" "}
          <a
            href={preview.source_url}
            target="_blank"
            rel="noreferrer"
            className="underline underline-offset-2"
          >
            {preview.source_url}
          </a>
        </p>
      )}
      <ul>
        {preview.lines.map((line) => (
          <PreviewLine key={line.line_number} line={line} />
        ))}
      </ul>
    </>
  );
}

function PreviewLine({ line }: { line: BulkLine }) {
  const chip = STATUS_CHIP[line.status];
  return (
    <li className="flex items-center gap-2.5 border-b px-3.5 py-2.5 last:border-b-0">
      <span className="flex min-w-0 flex-1 flex-col gap-0.5">
        {line.term && <b className="text-[0.9375rem] break-words">{line.term}</b>}
        {line.error && (
          <span className="text-danger-text text-[0.9375rem]">{messageFor(line.error)}</span>
        )}
        {line.context_sentence && (
          <span className="text-muted-foreground truncate text-[0.8125rem]">
            {line.context_sentence}
          </span>
        )}
        {line.duplicate_in_batch && (
          <span className="text-muted-foreground text-[0.8125rem]">repetido no lote</span>
        )}
      </span>
      <span className={cn(CHIP, chip.className)}>{chip.label}</span>
    </li>
  );
}
