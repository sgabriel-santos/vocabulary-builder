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
export const SAVE_ERROR_MESSAGE = "Não foi possível salvar a nota. Tente novamente.";
export const REPROCESS_HINT = "Reprocesse o termo para ligar as frases aos sentidos.";
