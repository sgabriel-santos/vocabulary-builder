import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { http } from "@/test/handlers";
import {
  installFakePush,
  removeFakePush,
  serveDeviceRegistration,
  serveReminders,
} from "@/test/push";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";

import { FirstSteps } from "./FirstSteps";

const button = () => screen.queryByRole("button", { name: "Me lembre mais tarde" });
const findButton = () => screen.findByRole("button", { name: "Me lembre mais tarde" });

function grantOnRequest(push: ReturnType<typeof installFakePush>, answer: NotificationPermission) {
  push.notification.requestPermission.mockImplementation(() => {
    push.notification.permission = answer;
    return Promise.resolve(answer);
  });
}

describe("Me lembre mais tarde", () => {
  afterEach(removeFakePush);

  it.each([
    ["today", "19:00", "Hoje às 19h a gente te lembra."],
    ["tomorrow", "07:30", "Amanhã às 7h30 a gente te lembra."],
  ] as const)("ativa e confirma (%s)", async (next, time, text) => {
    const push = installFakePush();
    grantOnRequest(push, "granted");
    serveReminders({ next_reminder: next, reminder_time: time });
    const sent = serveDeviceRegistration();
    let offers = 0;
    server.use(
      http.post("/api/v1/reminders/offers", ({ response }) => {
        offers += 1;
        return response.untyped(new Response(null, { status: 500 }));
      }),
    );
    await renderWithRouter(<FirstSteps />);

    await userEvent.click(await findButton());

    expect(await screen.findByRole("status")).toHaveTextContent(`Combinado! ${text}`);
    expect(button()).not.toBeInTheDocument();
    expect(sent).toMatchObject([{ activate: true }]);
    expect(offers).toBe(0);
  });

  it.each([
    ["sem primeira palavra", { first_word_available: false }, {}],
    ["com lembretes desligados", { status: "off" }, {}],
    ["sem chave pública", { vapid_public_key: null }, {}],
    ["bloqueado", {}, { permission: "denied" }],
    ["no computador", {}, { userAgent: "Mozilla/5.0 (X11; Linux x86_64)" }],
    ["já recebendo", {}, { permission: "granted", active: true }],
  ] as const)("não aparece %s", async (_, reminders, options) => {
    const push = installFakePush({
      ...options,
      ...("active" in options && { subscribedWith: [1, 2, 3] }),
    });
    if ("active" in options) {
      localStorage.setItem(
        "reminders:accepted",
        JSON.stringify({ userId: "user-1", state: "active" }),
      );
    }
    serveReminders(reminders);
    const { queryClient } = await renderWithRouter(<FirstSteps />);

    await screen.findByRole("heading", { name: "Vamos montar seu vocabulário em inglês" });
    await waitFor(() => {
      expect(queryClient.isFetching()).toBe(0);
    });
    expect(button()).not.toBeInTheDocument();
    expect(push.notification.requestPermission).not.toHaveBeenCalled();
  });

  it("negada some, sem mensagem", async () => {
    const push = installFakePush();
    grantOnRequest(push, "denied");
    serveReminders();
    await renderWithRouter(<FirstSteps />);

    await userEvent.click(await findButton());

    await waitFor(() => {
      expect(button()).not.toBeInTheDocument();
    });
    expect(screen.queryByRole("status")).not.toBeInTheDocument();
    expect(screen.queryByText(/Não foi possível/)).not.toBeInTheDocument();
  });

  it("falha mostra o erro e mantém o botão", async () => {
    installFakePush({ permission: "granted" });
    serveReminders();
    server.use(
      http.put("/api/v1/reminders/device", ({ response }) =>
        response.untyped(new Response(null, { status: 500 })),
      ),
    );
    await renderWithRouter(<FirstSteps />);

    await userEvent.click(await findButton());

    expect(
      await screen.findByText("Não foi possível ativar os lembretes. Tente novamente."),
    ).toBeInTheDocument();
    expect(button()).toBeInTheDocument();
  });
});
