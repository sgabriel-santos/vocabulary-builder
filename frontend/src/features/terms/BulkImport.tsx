import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { useState } from "react";

import { $api } from "@/api/client";
import type { components } from "@/api/schema";
import { Badge } from "@/components/ui/badge";
import { Button, buttonVariants } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { savedInNotice } from "@/features/languages/languages";
import { languagesQueryOptions } from "@/features/languages/useLanguages";

import { extractApiError, GENERIC_ERROR_MESSAGE, messageFor } from "./error-messages";
import { invalidateTerms } from "./useTermMutations";

type BulkLine = components["schemas"]["BulkLineResponse"];

const IMPORT_FAILED_MESSAGE = "Não foi possível importar. Nenhum termo foi salvo; tente novamente.";

const STATUS_BADGE = {
  new: { label: "Novo", variant: "default" },
  existing: { label: "Já existe", variant: "secondary" },
  invalid: { label: "Inválida", variant: "destructive" },
} as const;

function errorMessage(error: unknown, fallback: string): string {
  const apiError = extractApiError(error);
  return apiError ? messageFor(apiError) : fallback;
}

export function BulkImport() {
  const [text, setText] = useState("");
  const [sourceUrl, setSourceUrl] = useState("");
  const queryClient = useQueryClient();
  const languages = useQuery(languagesQueryOptions()).data;
  const preview = $api.useMutation("post", "/api/v1/terms/bulk/preview");
  const confirm = $api.useMutation("post", "/api/v1/terms/bulk", {
    onSuccess: () => invalidateTerms(queryClient),
  });

  function reset() {
    setText("");
    setSourceUrl("");
    preview.reset();
    confirm.reset();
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

  const result = preview.data;
  const validCount = result ? result.totals.new + result.totals.existing : 0;
  const busy = preview.isPending || confirm.isPending;
  const body = { text, source_url: sourceUrl.trim() || null };

  function discardPreview() {
    // A prévia vale só para o texto e o link que a geraram.
    preview.reset();
    confirm.reset();
  }

  return (
    <div className="space-y-4">
      <div className="space-y-2">
        <Label htmlFor="bulk-text">Lista de termos</Label>
        <p id="bulk-text-help" className="text-muted-foreground text-sm">
          Um termo por linha, no formato <code>termo</code> ou{" "}
          <code>termo | frase de contexto</code>.
        </p>
        <Textarea
          id="bulk-text"
          aria-describedby="bulk-text-help"
          value={text}
          rows={10}
          autoCapitalize="none"
          autoCorrect="off"
          spellCheck={false}
          disabled={confirm.isPending}
          onChange={(event) => {
            setText(event.target.value);
            discardPreview();
          }}
        />
      </div>
      <div className="space-y-2">
        <Label htmlFor="bulk-source-url">Link de origem (opcional)</Label>
        <p id="bulk-source-url-help" className="text-muted-foreground text-sm">
          Vale para todas as linhas. O minuto do link do YouTube é descartado: cada termo aparece
          num momento diferente.
        </p>
        <Input
          id="bulk-source-url"
          aria-describedby="bulk-source-url-help"
          type="url"
          inputMode="url"
          maxLength={2048}
          autoComplete="off"
          value={sourceUrl}
          disabled={confirm.isPending}
          onChange={(event) => {
            setSourceUrl(event.target.value);
            discardPreview();
          }}
        />
      </div>
      <Button
        variant={result ? "outline" : "default"}
        disabled={busy || text.trim() === ""}
        onClick={() => {
          confirm.reset();
          preview.mutate({ body });
        }}
      >
        {preview.isPending ? "Gerando prévia…" : "Pré-visualizar"}
      </Button>

      {preview.isError && (
        <p role="alert" className="text-destructive text-sm">
          {errorMessage(preview.error, GENERIC_ERROR_MESSAGE)}
        </p>
      )}

      {result && (
        <section className="space-y-4" aria-label="Prévia da importação">
          <p className="text-sm">
            {result.totals.new} novos · {result.totals.existing} já existem ·{" "}
            {result.totals.invalid} inválidas
          </p>
          {result.source_url && (
            <p className="text-sm break-all">
              Origem:{" "}
              <a
                href={result.source_url}
                target="_blank"
                rel="noreferrer"
                className="underline underline-offset-2"
              >
                {result.source_url}
              </a>
            </p>
          )}
          <ul className="divide-y">
            {result.lines.map((line) => (
              <PreviewLine key={line.line_number} line={line} />
            ))}
          </ul>
          {validCount === 0 && (
            <p className="text-muted-foreground text-sm">Nenhuma linha válida para importar.</p>
          )}
          {confirm.isError && (
            <p role="alert" className="text-destructive text-sm">
              {errorMessage(confirm.error, IMPORT_FAILED_MESSAGE)}
            </p>
          )}
          <Button
            className="w-full"
            disabled={busy || validCount === 0}
            onClick={() => {
              confirm.mutate({ body });
            }}
          >
            {confirm.isPending ? "Importando…" : "Importar"}
          </Button>
        </section>
      )}
    </div>
  );
}

function PreviewLine({ line }: { line: BulkLine }) {
  const badge = STATUS_BADGE[line.status];
  return (
    <li className="flex gap-3 py-2 text-sm">
      <span className="text-muted-foreground w-8 shrink-0 text-right tabular-nums">
        {line.line_number}
      </span>
      <div className="min-w-0 flex-1 space-y-1">
        <div className="flex flex-wrap items-center gap-2">
          <span className="font-medium break-words">{line.term || "—"}</span>
          <Badge variant={badge.variant}>{badge.label}</Badge>
          {line.duplicate_in_batch && (
            <span className="text-muted-foreground">repetido no lote</span>
          )}
        </div>
        {line.context_sentence && <p className="break-words">{line.context_sentence}</p>}
        {line.error && <p className="text-destructive">{messageFor(line.error)}</p>}
      </div>
    </li>
  );
}
