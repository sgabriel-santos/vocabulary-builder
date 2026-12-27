import { fireEvent, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { delay } from "msw";

import type { components } from "@/api/schema";
import { getMarker, setMarker } from "@/features/reminders/marker";
import { defaultSettings, http } from "@/test/handlers";
import {
  installFakePush,
  removeFakePush,
  serveDeviceRegistration,
  serveReminders,
  USER_ID,
} from "@/test/push";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";
import { mockDesktop } from "@/test/viewport";

import { SettingsForm } from "./SettingsForm";

type Settings = components["schemas"]["SettingsResponse"];

const DESKTOP_AGENT = "Mozilla/5.0 (X11; Linux x86_64) Chrome/140";

function serve(overrides: Partial<Settings> = {}) {
  const sent: Record<string, unknown>[] = [];
  let current: Settings = { ...defaultSettings(), ...overrides };
  server.use(
    http.get("/api/v1/settings", ({ response }) => response(200).json(current)),
    http.put("/api/v1/settings", async ({ request, response }) => {
      const body = (await request.json()) as Record<string, unknown>;
      sent.push(body);
      current = {
        ...current,
        reminders_enabled: (body.reminders_enabled ?? current.reminders_enabled) as boolean,
        reminder_time: (body.reminder_time ?? current.reminder_time) as string,
      };
      return response(200).json(current);
    }),
  );
  return sent;
}

const toggle = () => screen.findByRole("switch", { name: "Lembrar de estudar" });
const timeSelect = () => screen.queryByRole("combobox", { name: "Horário" });
const save = () => screen.getByRole("button", { name: "Salvar" });
const activateButton = () => screen.queryByRole("button", { name: "Ativar neste celular" });
const STREAK_HELP = "Com a ofensiva em risco, mais um aviso às 21h30.";

describe("RemindersSection", () => {
  beforeEach(() => {
    serveReminders();
  });
  afterEach(removeFakePush);

  it("fica escondido sem chave pública", async () => {
    installFakePush();
    serve();
    serveReminders({ vapid_public_key: null });
    await renderWithRouter(<SettingsForm />);

    await screen.findByRole("heading", { name: "Áudio" });
    expect(screen.queryByRole("heading", { name: "Lembretes" })).not.toBeInTheDocument();
  });

  it.each([
    ["celular", () => undefined],
    [
      "desktop",
      () => {
        mockDesktop();
      },
    ],
  ])("aparece uma única vez no %s", async (_, viewport) => {
    viewport();
    installFakePush();
    serve();
    await renderWithRouter(<SettingsForm />);

    await toggle();
    expect(screen.getAllByRole("heading", { name: "Lembretes" })).toHaveLength(1);
  });

  it("mostra o horário só com o interruptor ligado, e descartar volta ao salvo", async () => {
    installFakePush();
    serve();
    await renderWithRouter(<SettingsForm />);
    const user = userEvent.setup();

    expect(await toggle()).not.toBeChecked();
    expect(timeSelect()).not.toBeInTheDocument();
    await user.click(await toggle());
    expect(timeSelect()).toHaveTextContent("19:00");
    expect(screen.getByText("Alterações não salvas")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Descartar" }));
    expect(await toggle()).not.toBeChecked();
    expect(timeSelect()).not.toBeInTheDocument();
  });

  it("a partir das 20h não fala do aviso das 21h30", async () => {
    installFakePush();
    const sent = serve({ reminders_enabled: true });
    await renderWithRouter(<SettingsForm />);
    const user = userEvent.setup();

    expect(await screen.findByText(STREAK_HELP)).toBeInTheDocument();
    await user.click(screen.getByRole("combobox", { name: "Horário" }));
    const options = await screen.findAllByRole("option");
    expect(options).toHaveLength(31);
    expect(options[0]).toHaveTextContent("06:00");
    expect(options.at(-1)).toHaveTextContent("21:00");
    await user.click(screen.getByRole("option", { name: "20:00" }));
    expect(screen.queryByText(STREAK_HELP)).not.toBeInTheDocument();

    await user.click(save());
    await waitFor(() => {
      expect(sent).toHaveLength(1);
    });
    expect(sent[0]).toMatchObject({ reminder_time: "20:00" });
    expect(sent[0]).not.toHaveProperty("reminders_enabled");
  });

  it.each<[string, string, string | undefined]>([
    ["no celular, antes das 20h", "19:00", undefined],
    ["no computador, a partir das 20h", "20:00", DESKTOP_AGENT],
  ])("mostra o fuso da conta abaixo do horário: %s", async (_, time, userAgent) => {
    installFakePush({ userAgent });
    serveReminders({ time_zone: "America/Manaus" });
    serve({ reminders_enabled: true, reminder_time: time });
    await renderWithRouter(<SettingsForm />);

    expect(await screen.findByText("Horário do Amazonas")).toBeInTheDocument();
    expect(screen.getByRole("combobox", { name: "Horário" })).toHaveAccessibleDescription(
      time < "20:00" ? `Horário do Amazonas ${STREAK_HELP}` : "Horário do Amazonas",
    );
  });

  it("com os lembretes desligados não mostra o fuso", async () => {
    installFakePush();
    serveReminders({ time_zone: "America/Manaus" });
    serve();
    await renderWithRouter(<SettingsForm />);

    await toggle();
    expect(screen.queryByText("Horário do Amazonas")).not.toBeInTheDocument();
  });

  it.each<[string, Parameters<typeof installFakePush>[0]]>([
    ["Este celular recebe os avisos", { permission: "granted", subscribedWith: [1, 2, 3] }],
    ["Este celular ainda não recebe", {}],
    ["Notificações bloqueadas", { permission: "denied" }],
    ["Os avisos chegam só no celular", { userAgent: DESKTOP_AGENT }],
  ])("situação do aparelho: %s", async (title, options) => {
    installFakePush(options);
    if (options?.subscribedWith) setMarker({ userId: USER_ID, state: "active" });
    serve({ reminders_enabled: true });
    await renderWithRouter(<SettingsForm />);

    expect(await screen.findByText(title)).toBeInTheDocument();
    expect(activateButton() !== null).toBe(title === "Este celular ainda não recebe");
  });

  it("navegador sem push diz que não recebe avisos", async () => {
    installFakePush();
    Reflect.deleteProperty(navigator, "serviceWorker");
    serve({ reminders_enabled: true });
    await renderWithRouter(<SettingsForm />);

    expect(await screen.findByText("Este navegador não recebe avisos")).toBeInTheDocument();
  });

  it("'Ativar neste celular' pede a permissão e registra na hora", async () => {
    const push = installFakePush();
    push.notification.requestPermission.mockImplementation(() => {
      push.notification.permission = "granted";
      return Promise.resolve("granted");
    });
    const registered = serveDeviceRegistration();
    serve({ reminders_enabled: true });
    await renderWithRouter(<SettingsForm />);

    await userEvent.click(await screen.findByRole("button", { name: "Ativar neste celular" }));

    expect(await screen.findByText("Este celular recebe os avisos")).toBeInTheDocument();
    expect(registered).toMatchObject([{ activate: true }]);
  });

  it("salvar ligando abre o pedido uma vez, e negar mantém o salvamento", async () => {
    const push = installFakePush();
    push.notification.requestPermission.mockImplementation(() => {
      push.notification.permission = "denied";
      return Promise.resolve("denied");
    });
    const sent = serve();
    await renderWithRouter(<SettingsForm />);
    const user = userEvent.setup();

    await user.click(await toggle());
    expect(push.notification.requestPermission).not.toHaveBeenCalled();
    expect(screen.queryByText("Este celular ainda não recebe")).not.toBeInTheDocument();
    await user.click(save());

    expect(await screen.findByText("Configurações salvas.")).toBeInTheDocument();
    expect(await screen.findByText("Notificações bloqueadas")).toBeInTheDocument();
    expect(push.notification.requestPermission).toHaveBeenCalledTimes(1);
    expect(sent[0]).toMatchObject({ reminders_enabled: true });
    expect(await toggle()).toBeChecked();
  });

  it("o pedido abre no toque, sem esperar o salvamento, e não o segura", async () => {
    const push = installFakePush();
    push.notification.requestPermission.mockReturnValue(new Promise(() => undefined));
    serve();
    let release: () => void = () => undefined;
    const gate = new Promise<void>((resolve) => {
      release = resolve;
    });
    let received = false;
    server.use(
      http.put("/api/v1/settings", async ({ response }) => {
        received = true;
        await gate;
        return response(200).json({ ...defaultSettings(), reminders_enabled: true });
      }),
    );
    await renderWithRouter(<SettingsForm />);
    const user = userEvent.setup();

    await user.click(await toggle());
    // `fireEvent` é síncrono: um `await` antes do pedido faria a contagem ainda ser zero.
    fireEvent.click(save());
    expect(push.notification.requestPermission).toHaveBeenCalledTimes(1);

    await waitFor(() => {
      expect(received).toBe(true);
    });
    expect(screen.queryByText("Configurações salvas.")).not.toBeInTheDocument();
    release();
    expect(await screen.findByText("Configurações salvas.")).toBeInTheDocument();
  });

  it("no computador, salvar não pede permissão", async () => {
    const push = installFakePush({ userAgent: DESKTOP_AGENT });
    serve();
    await renderWithRouter(<SettingsForm />);
    const user = userEvent.setup();

    await user.click(await toggle());
    await user.click(save());

    expect(await screen.findByText("Os avisos chegam só no celular")).toBeInTheDocument();
    expect(push.notification.requestPermission).not.toHaveBeenCalled();
  });

  it("falha no registro avisa e mantém o salvamento", async () => {
    installFakePush({ permission: "granted" });
    server.use(
      http.put("/api/v1/reminders/device", ({ response }) =>
        response.untyped(new Response(null, { status: 500 })),
      ),
    );
    const sent = serve();
    await renderWithRouter(<SettingsForm />);
    const user = userEvent.setup();

    await user.click(await toggle());
    await user.click(save());

    expect(
      await screen.findByText("Não foi possível ativar os lembretes. Tente novamente."),
    ).toBeInTheDocument();
    expect(sent).toHaveLength(1);
  });

  it("desligar esquece uma ativação que ficou sem resposta", async () => {
    installFakePush();
    setMarker({ userId: USER_ID, state: "pending" });
    const sent = serve({ reminders_enabled: true });
    await renderWithRouter(<SettingsForm />);
    const user = userEvent.setup();

    await user.click(await toggle());
    await user.click(save());

    await waitFor(() => {
      expect(sent).toHaveLength(1);
    });
    expect(sent[0]).toMatchObject({ reminders_enabled: false });
    expect(getMarker()).toBeNull();
  });

  it("mantém o que foi desfeito enquanto salvava", async () => {
    installFakePush({ userAgent: DESKTOP_AGENT });
    serve();
    let release: () => void = () => undefined;
    const gate = new Promise<void>((resolve) => {
      release = resolve;
    });
    server.use(
      http.put("/api/v1/settings", async ({ response }) => {
        await gate;
        return response(200).json({ ...defaultSettings(), reminders_enabled: true });
      }),
    );
    await renderWithRouter(<SettingsForm />);
    const user = userEvent.setup();

    await user.click(await toggle());
    // A resposta chega à tela antes de o salvamento terminar de atualizar as outras consultas.
    server.use(
      http.get("/api/v1/reminders", async ({ response }) => {
        await delay(100);
        return response.untyped(new Response(null, { status: 500 }));
      }),
    );
    await user.click(save());
    await user.click(await toggle());
    release();

    expect(await screen.findByText("Configurações salvas.")).toBeInTheDocument();
    expect(await toggle()).not.toBeChecked();
    expect(screen.getByText("Alterações não salvas")).toBeInTheDocument();
  });

  it("acompanha os lembretes ligados fora do formulário", async () => {
    installFakePush();
    serve();
    const { queryClient } = await renderWithRouter(<SettingsForm />);
    expect(await toggle()).not.toBeChecked();

    serve({ reminders_enabled: true });
    await queryClient.invalidateQueries();

    await waitFor(async () => {
      expect(await toggle()).toBeChecked();
    });
    expect(screen.queryByText("Alterações não salvas")).not.toBeInTheDocument();
  });
});
