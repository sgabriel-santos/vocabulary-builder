import { ApiError } from "@/api/client";
import type { components } from "@/api/schema";
import { LIMIT_DESCRIPTIONS, LIMIT_TITLES } from "@/features/ai-usage/limit-messages";

export type ErrorInfo = components["schemas"]["ErrorInfo"];

export const GENERIC_ERROR_MESSAGE = "Não foi possível concluir a operação. Tente novamente.";
const STALE_MESSAGE = "Atualize a página e tente novamente.";
export const SENTENCE_LENGTH_MESSAGE = "A frase precisa ter de 1 a 300 caracteres.";

const FIELD_LABELS: Record<string, string> = {
  term: "Termo",
  context_sentence: "Frase em que apareceu",
  source_url: "Link da fonte",
  source_timestamp: "Minuto",
  notes: "Notas",
  distinction: "Distinção",
  definition: "Definição",
  definition_pt: "Definição em português",
  translation_pt: "Tradução",
  ipa: "IPA",
  pronunciation: "Pronúncia",
  interests: "Interesses",
};

// Campos obrigatórios do enriquecimento: a mensagem cita a faixa inteira (blueprint §2.8.4).
const RANGED_FIELDS = new Set(["definition", "definition_pt", "translation_pt"]);

function fieldLabel(field: string | null | undefined): string {
  return FIELD_LABELS[field ?? ""] ?? "O campo";
}

export function messageFor(info: ErrorInfo): string {
  switch (info.code) {
    case "term_required":
      return "Informe o termo.";
    case "term_no_alnum":
      return "O termo precisa ter ao menos uma letra ou número.";
    case "too_long":
      if (info.field === "text") return SENTENCE_LENGTH_MESSAGE;
      if (RANGED_FIELDS.has(info.field ?? "")) {
        return `${fieldLabel(info.field)} aceita de 1 a ${String(info.max)} caracteres.`;
      }
      return `${fieldLabel(info.field)} aceita até ${String(info.max)} caracteres.`;
    case "field_required":
      return `${fieldLabel(info.field)} aceita de 1 a ${String(info.max)} caracteres.`;
    case "sentence_required":
      return SENTENCE_LENGTH_MESSAGE;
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
      return `${LIMIT_TITLES.daily_limit}. ${LIMIT_DESCRIPTIONS.retry.daily_limit}`;
    case "ai_paused":
      return `${LIMIT_TITLES.paused}. ${LIMIT_DESCRIPTIONS.retry.paused}`;
    case "source_text_invalid":
      return "Escreva em português uma palavra ou expressão de até 100 caracteres.";
    case "suggestion_unavailable":
      return "Não deu para procurar agora.";
    case "term_processing":
      return "Este termo já está sendo processado.";
    case "invalid_cefr":
      return "Escolha um nível entre A1 e C2.";
    case "language_already_studied":
      return "Você já estuda este idioma.";
    case "language_not_studied":
      return "Este idioma não está no seu perfil.";
    case "invalid_term_type":
      return "Tipo de termo inválido para este idioma.";
    case "invalid_language":
      return "Idioma não suportado.";
    case "invalid_retention":
      return "Informe uma retenção entre 0,80 e 0,97.";
    case "invalid_new_per_day":
      return "Informe de 0 a 50 novos por dia.";
    case "invalid_reviews_per_day":
      return "Informe de 10 a 500 revisões por dia.";
    case "invalid_mastered_threshold":
      return "Informe de 14 a 365 dias.";
    case "invalid_leech_threshold":
      return "Informe de 2 a 20 lapsos.";
    case "no_enrichment":
    case "sentence_not_editable":
    case "sentence_not_found":
    case "no_merge_proposal":
    case "invalid_sense":
    case "audio_not_failed":
    case "audio_not_found":
      return STALE_MESSAGE;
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

/** Mensagem para qualquer erro de mutation: a do código da API ou a genérica. */
export function errorMessage(error: unknown): string {
  const info = extractApiError(error);
  return info ? messageFor(info) : GENERIC_ERROR_MESSAGE;
}
