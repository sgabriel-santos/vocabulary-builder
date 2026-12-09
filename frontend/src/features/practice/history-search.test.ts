import { validateHistorySearch } from "./history-search";

const validate = (search: Record<string, unknown>) =>
  validateHistorySearch(search as Parameters<typeof validateHistorySearch>[0]);

describe("validateHistorySearch", () => {
  it("página 1 sem params", () => {
    expect(validate({})).toEqual({ page: 1 });
  });

  it("mantém inteiros positivos, em número ou texto", () => {
    expect(validate({ page: 3 })).toEqual({ page: 3 });
    expect(validate({ page: "2" })).toEqual({ page: 2 });
  });

  it.each([0, -1, 1.5, "abc", null, Number.NaN])("valor inválido %s → 1", (page) => {
    expect(validate({ page })).toEqual({ page: 1 });
  });
});
