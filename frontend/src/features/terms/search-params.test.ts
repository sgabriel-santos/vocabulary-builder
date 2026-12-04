import { validateTermListSearch } from "./search-params";

// A URL pode trazer qualquer coisa; o tipo de entrada só existe para o router.
const validate = (search: Record<string, unknown>) =>
  validateTermListSearch(search as Parameters<typeof validateTermListSearch>[0]);

describe("validateTermListSearch", () => {
  it("aplica os defaults quando não há params", () => {
    expect(validate({})).toEqual({ q: "", sort: "recent", status: "all" });
  });

  it("mantém valores válidos", () => {
    expect(validate({ q: "give up", sort: "alpha", status: "merge_pending" })).toEqual({
      q: "give up",
      sort: "alpha",
      status: "merge_pending",
    });
  });

  it("descarta valores desconhecidos ou de tipo errado", () => {
    expect(validate({ q: 42, sort: "popular", status: "done" })).toEqual({
      q: "",
      sort: "recent",
      status: "all",
    });
  });
});
