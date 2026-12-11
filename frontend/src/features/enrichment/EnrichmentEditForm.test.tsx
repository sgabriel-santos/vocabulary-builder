import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { enrichment, payload, TERM_ID, termDetail } from "@/features/terms/test-data";
import { http } from "@/test/handlers";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";

import { EnrichmentEditForm } from "./EnrichmentEditForm";

function servePatch(result: "ok" | "error" = "ok") {
  const bodies: unknown[] = [];
  server.use(
    http.patch("/api/v1/terms/{term_id}/enrichment", async ({ request, response }) => {
      bodies.push(await request.json());
      if (result === "error") {
        return response(422).json({
          detail: { code: "field_required", field: "definition", max: 300 },
        });
      }
      return response(200).json(termDetail({ enrichment: enrichment() }));
    }),
  );
  return bodies;
}

async function renderForm() {
  const onDone = vi.fn();
  await renderWithRouter(
    <EnrichmentEditForm termId={TERM_ID} payload={payload()} onDone={onDone} />,
  );
  return { onDone, user: userEvent.setup() };
}

describe("EnrichmentEditForm", () => {
  it("envia só os campos alterados", async () => {
    const bodies = servePatch();
    const { onDone, user } = await renderForm();

    const translation = screen.getAllByLabelText("Tradução")[1];
    if (!translation) throw new Error("tradução do sentido 2 ausente");
    await user.clear(translation);
    await user.type(translation, "parar com (um hábito)");
    const ipa = screen.getByLabelText("IPA");
    await user.clear(ipa);
    await user.type(ipa, "/ɡɪv ʌp/");
    await user.click(screen.getByRole("combobox", { name: "Registro" }));
    await user.click(await screen.findByRole("option", { name: "informal" }));
    await user.click(screen.getByRole("button", { name: "Salvar" }));

    expect(await screen.findByText("Enriquecimento atualizado.")).toBeInTheDocument();
    expect(bodies).toEqual([
      {
        senses: [{ index: 1, translation_pt: "parar com (um hábito)" }],
        pronunciation: "/ɡɪv ʌp/",
        register: "informal",
      },
    ]);
    expect(onDone).toHaveBeenCalledOnce();
  });

  it("sem mudanças, fecha sem chamar a API", async () => {
    const bodies = servePatch();
    const { onDone, user } = await renderForm();

    await user.click(screen.getByRole("button", { name: "Salvar" }));

    expect(onDone).toHaveBeenCalledOnce();
    expect(bodies).toEqual([]);
  });

  it("mostra o erro de validação do servidor e continua aberto", async () => {
    servePatch("error");
    const { onDone, user } = await renderForm();

    const [definition] = screen.getAllByLabelText("Definição");
    if (!definition) throw new Error("definição ausente");
    await user.clear(definition);
    await user.type(definition, " ");
    await user.click(screen.getByRole("button", { name: "Salvar" }));

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Definição aceita de 1 a 300 caracteres.",
    );
    expect(onDone).not.toHaveBeenCalled();
  });

  it("cancelar não chama a API", async () => {
    const bodies = servePatch();
    const { onDone, user } = await renderForm();

    await user.type(screen.getByLabelText("IPA"), "x");
    await user.click(screen.getByRole("button", { name: "Cancelar" }));

    expect(onDone).toHaveBeenCalledOnce();
    expect(bodies).toEqual([]);
  });
});
