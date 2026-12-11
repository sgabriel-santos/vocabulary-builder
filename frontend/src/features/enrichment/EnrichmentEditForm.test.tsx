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

async function renderForm(
  language: "en" | "ko" = "en",
  data: ReturnType<typeof payload> = payload(),
) {
  const onDone = vi.fn();
  await renderWithRouter(
    <EnrichmentEditForm termId={TERM_ID} payload={data} language={language} onDone={onDone} />,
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
    const ipa = screen.getByLabelText("Pronúncia (IPA)");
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

    const [definition] = screen.getAllByLabelText(/^Definição em /);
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

    await user.type(screen.getByLabelText("Pronúncia (IPA)"), "x");
    await user.click(screen.getByRole("button", { name: "Cancelar" }));

    expect(onDone).toHaveBeenCalledOnce();
    expect(bodies).toEqual([]);
  });

  it("inglês mostra a definição em português de cada sentido", async () => {
    await renderForm("en");

    expect(screen.getAllByLabelText("Definição em português").length).toBeGreaterThan(0);
  });

  it("coreano não oferece phrasal verb no tipo", async () => {
    const { user } = await renderForm("ko");

    await user.click(screen.getByRole("combobox", { name: "Tipo" }));
    expect(screen.queryByRole("option", { name: "phrasal verb" })).not.toBeInTheDocument();
  });

  it("inglês oferece phrasal verb no tipo", async () => {
    const { user } = await renderForm("en");

    await user.click(screen.getByRole("combobox", { name: "Tipo" }));
    expect(await screen.findByRole("option", { name: "phrasal verb" })).toBeInTheDocument();
  });

  it("coreano envia definition, definition_pt e pronunciation alterados", async () => {
    const bodies = servePatch();
    const base = payload();
    const [first] = base.senses;
    if (!first) throw new Error("sentido ausente");
    const { user } = await renderForm("ko", {
      ...base,
      senses: [{ ...first, definition: "먹다", definition_pt: "comer" }],
    });

    const definition = await screen.findByLabelText(/^Definição em (coreano|ko)$/);
    await user.clear(definition);
    await user.type(definition, "밥을 먹다");
    const definitionPt = screen.getByLabelText("Definição em português");
    await user.clear(definitionPt);
    await user.type(definitionPt, "comer arroz");
    const romanization = screen.getByLabelText("Romanização");
    await user.clear(romanization);
    await user.type(romanization, "meogda");
    await user.click(screen.getByRole("button", { name: "Salvar" }));

    expect(await screen.findByText("Enriquecimento atualizado.")).toBeInTheDocument();
    expect(bodies).toEqual([
      {
        senses: [{ index: 0, definition: "밥을 먹다", definition_pt: "comer arroz" }],
        pronunciation: "meogda",
      },
    ]);
  });
});
