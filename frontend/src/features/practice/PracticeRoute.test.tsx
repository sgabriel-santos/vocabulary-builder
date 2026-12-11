import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { LanguageSwitcher } from "@/features/languages/LanguageSwitcher";
import { http } from "@/test/handlers";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";

import { PracticeRoute } from "./PracticeRoute";
import { drawnTerm, drawResult } from "./test-data";

function languages(active: "en" | "ko") {
  return {
    active,
    studying: [
      { language: "en" as const, name: "Inglês", due_count: 0 },
      { language: "ko" as const, name: "Coreano", due_count: 0 },
    ],
    available: [],
  };
}

describe("PracticeRoute", () => {
  it("trocar o idioma ativo sorteia de novo, com os termos do novo idioma", async () => {
    let active: "en" | "ko" = "en";
    let draws = 0;
    server.use(
      http.get("/api/v1/languages", ({ response }) => response(200).json(languages(active))),
      http.put("/api/v1/languages/active", ({ response }) => {
        active = "ko";
        return response(200).json(languages("ko"));
      }),
      http.post("/api/v1/practice/draws", ({ response }) => {
        draws++;
        const term = drawnTerm(draws);
        return response(200).json(
          drawResult([{ ...term, text: active === "ko" ? "단어" : "word" }], 5),
        );
      }),
    );
    await renderWithRouter(
      <>
        <LanguageSwitcher />
        <PracticeRoute />
      </>,
      { path: "/practice" },
    );
    const user = userEvent.setup();

    expect(await screen.findByText("word")).toBeInTheDocument();
    await user.click(await screen.findByRole("button", { name: "Idioma: Inglês" }));
    await user.click(screen.getByRole("menuitemradio", { name: /Coreano/ }));

    expect(await screen.findByText("단어")).toBeInTheDocument();
    await waitFor(() => {
      expect(screen.queryByText("word")).not.toBeInTheDocument();
    });
    expect(draws).toBe(2);
  });
});
