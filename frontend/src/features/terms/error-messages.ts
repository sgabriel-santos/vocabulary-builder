import { ApiError } from "@/api/client";
import type { components } from "@/api/schema";
import { formatUsd } from "@/features/enrichment/format";

export type ErrorInfo = components["schemas"]["ErrorInfo"];

export const GENERIC_ERROR_MESSAGE = "Não foi possível concluir a operação. Tente novamente.";

const FIELD_LABELS: Record<string, string> = {
  term: "Termo",
  context_sentence: "Frase de contexto",
  source_url: "URL da fonte",
  source_timestamp: "Timestamp",
  notes: "Notas",
};

export function messageFor(info: ErrorInfo): string {
  switch (info.code) {
    case "term_required":
      return "Informe o termo.";
    case "term_no_alnum":
      return "O termo precisa ter ao menos uma letra ou número.";
    case "too_long":
      return `${FIELD_LABELS[info.field ?? ""] ?? "O campo"} aceita até ${String(info.max)} caracteres.`;
    case "invalid_url":
      return "Informe uma URL começando com http:// ou https://.";
    case "invalid_timestamp":
      return "Use o formato ss, mm:ss ou h:mm:ss.";
    case "notes_overflow":
      return "As notas do termo ultrapassariam 2000 caracteres. Edite as notas existentes.";
    case "batch_too_large":
      return "O lote aceita até 1000 linhas. Divida a lista em partes.";
    case "no_valid_lines":
      return "Nenhuma linha válida para importar.";
    case "term_not_found":
      return "Termo não encontrado.";
    case "occurrence_not_found":
      return "Ocorrência não encontrada.";
    case "term_conflict":
      return `Já existe o termo ${info.existing_term?.text ?? ""}.`;
    case "daily_limit_reached":
      return `Limite diário de IA atingido (${formatUsd(info.limit ?? "0")}). O enriquecimento volta amanhã ou ao aumentar o limite.`;
    default:
      return GENERIC_ERROR_MESSAGE;
  }
}

/** Erro de negócio da API (`detail` com `code`); `undefined` para qualquer outro erro. */
export function extractApiError(error: unknown): ErrorInfo | undefined {
  if (!(error instanceof ApiError)) return undefined;
  const body = error.body;
  if (typeof body !== "object" || body === null || !("detail" in body)) return undefined;
  const detail = body.detail;
  if (typeof detail !== "object" || detail === null || !("code" in detail)) return undefined;
  if (typeof detail.code !== "string") return undefined;
  return detail as ErrorInfo;
}
