/** Temas prontos (RN-007), na ordem da tela; os códigos são os da API. */
export const INTEREST_TOPICS = [
  { code: "travel", label: "Viagens" },
  { code: "technology", label: "Tecnologia" },
  { code: "work", label: "Trabalho" },
  { code: "studies", label: "Estudos" },
  { code: "movies_series", label: "Séries e filmes" },
  { code: "music", label: "Música" },
  { code: "books", label: "Livros" },
  { code: "games", label: "Jogos" },
  { code: "sports", label: "Esportes" },
  { code: "cooking", label: "Culinária" },
  { code: "health", label: "Saúde" },
  { code: "nature", label: "Natureza" },
  { code: "animals", label: "Animais" },
  { code: "art", label: "Arte" },
  { code: "fashion", label: "Moda" },
  { code: "news", label: "Notícias" },
  { code: "family", label: "Família" },
  { code: "science", label: "Ciência" },
] as const;

export const INTERESTS_TEXT_MAX = 500;

/** Os temas escolhidos na ordem da tela, para a comparação não depender da ordem de escolha. */
export function orderTopics(topics: readonly string[]): string[] {
  return INTEREST_TOPICS.map((topic) => topic.code).filter((code) => topics.includes(code));
}
