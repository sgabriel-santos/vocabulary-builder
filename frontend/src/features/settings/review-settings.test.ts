import { parseIntegerInRange, parseRetention, parseReviewInputs } from "./review-settings";

describe("parseRetention", () => {
  it.each([
    ["0,92", "0.92"],
    ["0.9", "0.90"],
    ["0,80", "0.80"],
    [" 0,97 ", "0.97"],
  ])("%j → %j", (input, expected) => {
    expect(parseRetention(input)).toBe(expected);
  });

  it.each(["0,79", "0,98", "1", "0,925", "abc", ""])("%j é inválido", (input) => {
    expect(parseRetention(input)).toBeUndefined();
  });
});

describe("parseIntegerInRange", () => {
  it("aceita os extremos e recusa fora da faixa, decimais e texto", () => {
    expect(parseIntegerInRange("0", 0, 50)).toBe(0);
    expect(parseIntegerInRange("50", 0, 50)).toBe(50);
    expect(parseIntegerInRange("51", 0, 50)).toBeUndefined();
    expect(parseIntegerInRange("1,5", 0, 50)).toBeUndefined();
    expect(parseIntegerInRange("-1", 0, 50)).toBeUndefined();
    expect(parseIntegerInRange("", 0, 50)).toBeUndefined();
  });
});

describe("parseReviewInputs", () => {
  it("devolve os códigos de todos os campos inválidos", () => {
    expect(
      parseReviewInputs({
        desired_retention: "0,5",
        new_cards_per_day: "10",
        reviews_per_day: "5",
        mastered_stability_days: "60",
        leech_lapses: "1",
      }).errors,
    ).toEqual({
      desired_retention: "invalid_retention",
      reviews_per_day: "invalid_reviews_per_day",
      leech_lapses: "invalid_leech_threshold",
    });
  });
});
