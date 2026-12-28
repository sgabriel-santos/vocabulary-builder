import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import type { components } from "@/api/schema";
import { enrichment, termDetail } from "@/features/terms/test-data";
import { http } from "@/test/handlers";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";

import { ReprocessButton } from "./ReprocessButton";

type TermStatus = components["schemas"]["TermStatus"];

function serveReprocess(fail = false) {
  const calls = { count: 0 };
  server.use(
    http.post("/api/v1/terms/{term_id}/reprocess", ({ response }) => {
      calls.count += 1;
      if (fail) {
        return response(409).json({
          detail: { code: "daily_limit_reached" },
        });
      }
      return response(200).json(termDetail({ status: "pending" }));
    }),
  );
  return calls;
}

describe("ReprocessButton", () => {
  it.each<TermStatus>(["pending", "enriching"])("não aparece em termo %s", async (status) => {
    await renderWithRouter(<ReprocessButton term={termDetail({ status })} />);

    expect(screen.queryByRole("button", { name: "Reprocessar" })).not.toBeInTheDocument();
  });

  it.each<TermStatus>(["ready", "failed", "unrecognized"])(
    "sem edições, reprocessa termo %s direto",
    async (status) => {
      const calls = serveReprocess();
      await renderWithRouter(
        <ReprocessButton term={termDetail({ status, enrichment: enrichment() })} />,
      );

      await userEvent.setup().click(screen.getByRole("button", { name: "Reprocessar" }));

      await vi.waitFor(() => {
        expect(calls.count).toBe(1);
      });
      expect(screen.queryByRole("alertdialog")).not.toBeInTheDocument();
    },
  );

  it("com edições, confirma antes", async () => {
    const calls = serveReprocess();
    await renderWithRouter(
      <ReprocessButton term={termDetail({ enrichment: enrichment({ edited_by_user: true }) })} />,
    );
    const user = userEvent.setup();

    await user.click(screen.getByRole("button", { name: "Reprocessar" }));
    const dialog = await screen.findByRole("alertdialog");
    expect(dialog).toHaveTextContent("Reprocessar substituirá suas edições em give up. Continuar?");
    expect(calls.count).toBe(0);
    await user.click(within(dialog).getByRole("button", { name: "Reprocessar" }));

    await vi.waitFor(() => {
      expect(calls.count).toBe(1);
    });
  });

  it("com o limite atingido, mostra o aviso sem valores", async () => {
    serveReprocess(true);
    await renderWithRouter(<ReprocessButton term={termDetail({ status: "failed" })} />);

    await userEvent.setup().click(screen.getByRole("button", { name: "Reprocessar" }));

    expect(
      await screen.findByText("Você atingiu o limite diário de uso da IA"),
    ).toBeInTheDocument();
    expect(screen.getByText("Tente de novo amanhã.")).toBeInTheDocument();
    expect(screen.queryByText(/US\$/)).not.toBeInTheDocument();
  });
});
