import { validateTermListSearch } from "./search-params";

// A URL pode trazer qualquer coisa; o tipo de entrada só existe para o router.
const validate = (search: Record<string, unknown>) =>
  validateTermListSearch(search as Parameters<typeof validateTermListSearch>[0]);

describe("validateTermListSearch", () => {
  it("aplica os defaults quando não há params", () => {
    expect(validate({})).toEqual({ q: "", sort: "recent", status: "all", mastery: "all" });
  });

  it("mantém valores válidos", () => {
    expect(
      validate({ q: "give up", sort: "alpha", status: "merge_pending", mastery: "leech" }),
    ).toEqual({
      q: "give up",
      sort: "alpha",
      status: "merge_pending",
      mastery: "leech",
    });
  });

  it("descarta valores desconhecidos ou de tipo errado", () => {
    expect(validate({ q: 42, sort: "popular", status: "done", mastery: "expert" })).toEqual({
      q: "",
      sort: "recent",
      status: "all",
      mastery: "all",
    });
  });

  it("mantém o termo selecionado", () => {
    expect(validate({ selected: "abc" }).selected).toBe("abc");
    expect(validate({ selected: 1 })).not.toHaveProperty("selected");
  });
});
