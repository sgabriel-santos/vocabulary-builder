import type { components } from "@/api/schema";

export type Rating = components["schemas"]["Rating"];

export const RATINGS: readonly { value: Rating; label: string; help: string }[] = [
  { value: "again", label: "Again", help: "Não lembrei ou lembrei o sentido errado." },
  { value: "hard", label: "Hard", help: "Lembrei com esforço ou só em parte." },
  { value: "good", label: "Good", help: "Lembrei." },
  { value: "easy", label: "Easy", help: "Lembrei na hora, sem esforço." },
];

export const STALE_MESSAGE = "Este cartão já foi revisado em outra tela. Atualizando…";
export const DELETED_MESSAGE = "Este termo foi excluído.";
export const REPROCESS_HINT = "Reprocesse o termo para ligar as frases aos sentidos.";

export type Mastery = components["schemas"]["Mastery"];

export const MASTERY_LABELS: Record<Mastery, string> = {
  new: "Novo",
  learning: "Aprendendo",
  review: "Em revisão",
  mastered: "Dominado",
  leech: "Problemático",
};
export const SUSPENDED_LABEL = "Suspenso";

export const UNDO_UNAVAILABLE_MESSAGE = "Não é mais possível desfazer esta nota.";
export const UNDO_ERROR_MESSAGE = "Não foi possível desfazer. Tente novamente.";
export const SUSPEND_ERROR_MESSAGE = "Não foi possível suspender o cartão. Tente novamente.";

export function leechMessage(lapses: number): string {
  return `Você esqueceu este termo ${String(lapses)} vezes. Que tal rever a definição, adicionar contexto ou suspender?`;
}

export const SWITCH_TO_RECOGNITION = "Trocar para reconhecimento";

export const MC_QUESTION = "Qual é o significado?";
export const LISTENING_TITLE = "Ouça a frase";
export const LISTENING_EYEBROW = "Escuta";
export const LISTENING_HELP = "Entendeu o termo e a frase? Veja a resposta para conferir.";
export const REVEAL_ANSWER = "Mostrar resposta";
export const RECALL_HINT = "Lembre o significado antes de ver a resposta.";
export const GRADE_HELP_TITLE = "O que significa cada nota";
export const GAP_TITLE = "Complete a frase";
export const MC_WRONG = "Resposta errada. A certa está marcada.";
export const SUGGESTED_LABEL = "sugerida";
export const EXERCISE_STALE_MESSAGE = "O cartão mudou. Carregando de novo.";
export const RETRY = "Tentar de novo";
export const GRADE_FAILED_TITLE = "Sua nota não foi salva";
export const CHOICE_KEPT = "Sua resposta continua marcada.";
export const TEXT_KEPT = "O que você escreveu continua aqui.";
export const CARD_KEPT = "Seu cartão continua aqui.";
export const SLOW_MESSAGE = "Está demorando mais que o normal. Ainda tentando…";
export const SAVING_MESSAGE = "Salvando a nota";
export const GAP_HINT = "Dica";
export const GAP_SUBMIT = "Enviar";
export const GAP_CORRECT = "Certo!";
export const GAP_CLOSE_FORM = "Certo! Na frase, a forma é";
export const GAP_CLOSE_TYPO = "Quase! Era";
export const GAP_WRONG = "A resposta era";

/** `{esperado}`: partes unidas por " … " (gave … up) ou a parte única. */
export function expectedLabel(parts: readonly string[]): string {
  return parts.join(" … ");
}

/** `kept`: o que continua na tela depois da falha. */
export function retryText(offline: boolean, kept: string): string {
  return `${kept} ${offline ? "Quando a conexão voltar," : "Espere alguns segundos e"} tente de novo.`;
}

export function gradeFailedText(offline: boolean): string {
  return offline
    ? "Você está sem internet. Quando a conexão voltar, toque na nota de novo."
    : "O Nexo não respondeu. Espere alguns segundos e toque na nota de novo.";
}
