import { $api } from "@/api/client";

/** `PATCH /cards/{id}`; cada tela decide o que recarregar depois (sessão ou detalhe). */
export function useSuspendCard() {
  return $api.useMutation("patch", "/api/v1/cards/{card_id}");
}
