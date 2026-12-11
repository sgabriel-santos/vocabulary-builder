import { languageName } from "./languages";

describe("languageName", () => {
  it("usa o nome devolvido pela API", () => {
    const languages = {
      active: "en" as const,
      studying: [{ language: "en" as const, name: "Inglês", due_count: 0 }],
      available: [{ language: "ko" as const, name: "Coreano" }],
    };

    expect(languageName("ko", languages)).toBe("Coreano");
  });

  it("não mostra o código enquanto os idiomas não carregaram", () => {
    expect(languageName("ko", undefined)).toBe("Coreano");
  });
});
