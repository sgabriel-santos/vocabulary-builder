import { useQueryClient } from "@tanstack/react-query";

import { $api } from "@/api/client";
import { invalidateProgress } from "@/features/progress/queries";
import { extractApiError } from "@/features/terms/error-messages";

export const TEXT_LENGTH_MESSAGE = "Escreva de 1 a 400 caracteres";
export const DAILY_LIMIT_MESSAGE = "Limite diário de IA atingido. A prática volta amanhã.";
export const AI_PAUSED_MESSAGE = "A IA está em pausa por enquanto. A prática volta em breve.";
export const EVALUATION_FAILED_MESSAGE = "Não foi possível avaliar agora";

export const ROUNDS_KEY = ["get", "/api/v1/practice/rounds"] as const;
/** Prefixo do detalhe de todos os termos (seção "Frases que você escreveu"). */
export const TERM_DETAILS_KEY = ["get", "/api/v1/terms/{term_id}"] as const;

export interface SubmitFailure {
  /** Mensagem geral; `undefined` quando o erro é mostrado nos próprios termos. */
  message: string | undefined;
  /** Termos que deixaram de ser elegíveis (409 `practice_terms_unavailable`). */
  unavailableTermIds: string[];
  /** Falha da IA ou da rede: o botão de envio vira "Tentar de novo" (RF-010). */
  retryable: boolean;
}

/** Erros do envio (§2.7); em todos o texto digitado continua no campo (RF-010). */
export function submitFailure(error: unknown): SubmitFailure {
  const info = extractApiError(error);
  switch (info?.code) {
    case "practice_terms_unavailable":
      return { message: undefined, unavailableTermIds: info.term_ids ?? [], retryable: false };
    case "daily_limit_reached":
      return { message: DAILY_LIMIT_MESSAGE, unavailableTermIds: [], retryable: false };
    case "ai_paused":
      return { message: AI_PAUSED_MESSAGE, unavailableTermIds: [], retryable: false };
    case "text_required":
    case "too_long":
      return { message: TEXT_LENGTH_MESSAGE, unavailableTermIds: [], retryable: false };
    default:
      return { message: EVALUATION_FAILED_MESSAGE, unavailableTermIds: [], retryable: true };
  }
}

/** `POST /practice/attempts`; o histórico passa a incluir a rodada ou a tentativa nova. */
export function useSubmitAttempt() {
  const queryClient = useQueryClient();
  return $api.useMutation("post", "/api/v1/practice/attempts", {
    onSuccess: () =>
      Promise.all([
        queryClient.invalidateQueries({ queryKey: ROUNDS_KEY }),
        queryClient.invalidateQueries({ queryKey: TERM_DETAILS_KEY }),
        invalidateProgress(queryClient),
      ]),
  });
}
