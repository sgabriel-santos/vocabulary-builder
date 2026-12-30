import type { Language } from "@/features/languages/languages";

export type LearnMoreTopic = "level" | "interests";

interface Example {
  label: string;
  /** Antes do termo, o termo e depois dele. */
  sentence: readonly [string, string, string];
  translation: string;
}

export const LEARN_MORE_EXAMPLES: Record<
  LearnMoreTopic,
  Record<Language, readonly [Example, Example]>
> = {
  level: {
    en: [
      {
        label: "A2 · palavras simples",
        sentence: ["I ", "look forward to", " the party."],
        translation: "Mal posso esperar pela festa.",
      },
      {
        label: "C1 · vocabulário avançado",
        sentence: ["I ", "look forward to", " hearing your thoughts on the proposal."],
        translation: "Aguardo sua opinião sobre a proposta.",
      },
    ],
    ko: [
      {
        label: "A2 · palavras simples",
        sentence: ["파티가 ", "기대돼요", "."],
        translation: "Mal posso esperar pela festa.",
      },
      {
        label: "C1 · vocabulário avançado",
        sentence: ["제안서에 대해 어떤 의견을 주실지 ", "기대돼요", "."],
        translation: "Aguardo sua opinião sobre a proposta.",
      },
    ],
  },
  interests: {
    en: [
      {
        label: "Sem interesses",
        sentence: ["I ", "look forward to", " the weekend."],
        translation: "Mal posso esperar pelo fim de semana.",
      },
      {
        label: "Com Viagens",
        sentence: ["I ", "look forward to", " our trip to Lisbon."],
        translation: "Mal posso esperar pela nossa viagem a Lisboa.",
      },
    ],
    ko: [
      {
        label: "Sem interesses",
        sentence: ["주말이 ", "기대돼요", "."],
        translation: "Mal posso esperar pelo fim de semana.",
      },
      {
        label: "Com Viagens",
        sentence: ["부산 여행이 ", "기대돼요", "."],
        translation: "Mal posso esperar pela viagem a Busan.",
      },
    ],
  },
};
