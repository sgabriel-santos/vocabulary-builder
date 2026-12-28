import { ApiError } from "@/api/client";

import {
  type ErrorInfo,
  extractApiError,
  GENERIC_ERROR_MESSAGE,
  messageFor,
} from "./error-messages";

describe("messageFor", () => {
  it.each<[ErrorInfo, string]>([
    [{ code: "term_required", field: "term" }, "Informe o termo."],
    [{ code: "term_no_alnum", field: "term" }, "O termo precisa ter ao menos uma letra ou número."],
    [{ code: "too_long", field: "term", max: 200 }, "Termo aceita até 200 caracteres."],
    [
      { code: "too_long", field: "context_sentence", max: 1000 },
      "Frase em que apareceu aceita até 1000 caracteres.",
    ],
    [
      { code: "too_long", field: "source_url", max: 2048 },
      "Link da fonte aceita até 2048 caracteres.",
    ],
    [{ code: "too_long", field: "notes", max: 2000 }, "Notas aceita até 2000 caracteres."],
    [{ code: "invalid_url" }, "Informe uma URL começando com http:// ou https://."],
    [{ code: "invalid_timestamp" }, "Use o formato ss, mm:ss ou h:mm:ss."],
    [
      { code: "notes_overflow" },
      "As notas do termo ultrapassariam 2000 caracteres. Edite as notas existentes.",
    ],
    [{ code: "batch_too_large" }, "O lote aceita até 1000 linhas. Divida a lista em partes."],
    [
      { code: "daily_limit_reached", spent: "0.5123", limit: "0.50" },
      "Limite diário de IA atingido (US$ 0,50). O enriquecimento volta amanhã ou ao aumentar o limite.",
    ],
    [{ code: "ai_paused" }, "A IA está em pausa por enquanto. Tente de novo mais tarde."],
    [{ code: "invalid_term_type" }, "Tipo de termo inválido para este idioma."],
    [{ code: "no_valid_lines" }, "Nenhuma linha válida para importar."],
    [
      { code: "field_required", field: "definition", max: 300 },
      "Definição aceita de 1 a 300 caracteres.",
    ],
    [
      { code: "too_long", field: "translation_pt", max: 200 },
      "Tradução aceita de 1 a 200 caracteres.",
    ],
    [{ code: "too_long", field: "ipa", max: 200 }, "IPA aceita até 200 caracteres."],
    [{ code: "too_long", field: "interests", max: 500 }, "Interesses aceita até 500 caracteres."],
    [
      { code: "sentence_required", field: "text", max: 300 },
      "A frase precisa ter de 1 a 300 caracteres.",
    ],
    [{ code: "too_long", field: "text", max: 300 }, "A frase precisa ter de 1 a 300 caracteres."],
    [{ code: "term_processing" }, "Este termo já está sendo processado."],
    [{ code: "invalid_cost_limit" }, "Informe um valor entre US$ 0,00 e US$ 10,00."],
    [{ code: "invalid_cefr" }, "Escolha um nível entre A1 e C2."],
    [{ code: "no_enrichment" }, "Atualize a página e tente novamente."],
    [{ code: "sentence_not_editable" }, "Atualize a página e tente novamente."],
    [{ code: "no_merge_proposal" }, "Atualize a página e tente novamente."],
    [{ code: "term_not_found" }, "Termo não encontrado."],
    [{ code: "occurrence_not_found" }, "Ocorrência não encontrada."],
    [
      { code: "term_conflict", existing_term: { id: "1", text: "give up" } },
      "Já existe o termo give up.",
    ],
  ])("%o → %s", (info, expected) => {
    expect(messageFor(info)).toBe(expected);
  });

  it("usa a mensagem genérica para código desconhecido", () => {
    expect(messageFor({ code: "something_new" } as unknown as ErrorInfo)).toBe(
      GENERIC_ERROR_MESSAGE,
    );
  });
});

describe("extractApiError", () => {
  it("lê o detail estruturado de um ApiError", () => {
    const error = new ApiError(422, { detail: { code: "invalid_url", field: "source_url" } });

    expect(extractApiError(error)).toEqual({ code: "invalid_url", field: "source_url" });
  });

  it.each([
    ["detail em texto (401/403)", new ApiError(401, { detail: "Not authenticated" })],
    [
      "422 de validação do FastAPI",
      new ApiError(422, { detail: [{ type: "missing", loc: ["body", "term"] }] }),
    ],
    ["corpo vazio", new ApiError(500, undefined)],
    ["erro que não é da API", new TypeError("Failed to fetch")],
  ])("devolve undefined para %s", (_, error) => {
    expect(extractApiError(error)).toBeUndefined();
  });
});
