import { $api } from "@/api/client";

/** `POST /practice/draws`: sorteio inicial, "Sortear de novo" e "Trocar"; nada é gravado (RN-007). */
export function usePracticeDraw() {
  return $api.useMutation("post", "/api/v1/practice/draws");
}
