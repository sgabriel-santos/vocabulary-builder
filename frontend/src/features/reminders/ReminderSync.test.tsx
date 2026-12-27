import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { LogoutButton } from "@/features/auth/LogoutButton";
import { SettingsForm } from "@/features/settings/SettingsForm";
import { defaultSettings, http } from "@/test/handlers";
import {
  installFakePush,
  PUBLIC_KEY,
  removeFakePush,
  serveDeviceRegistration,
  USER_ID,
} from "@/test/push";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";

import { setMarker } from "./marker";
import { listenForReminderTaps } from "./open-reminder";
import { ReminderSync } from "./ReminderSync";

function serveAccount() {
  server.use(
    http.get("/api/v1/auth/me", ({ response }) =>
      response(200).json({ id: USER_ID, email: "voce@exemplo.com" }),
    ),
    http.get("/api/v1/reminders", ({ response }) =>
      response(200).json({
        status: "never",
        reminder_time: "19:00",
        offer: null,
        first_word_available: false,
        next_reminder: "today",
        time_zone: "America/Sao_Paulo",
        vapid_public_key: PUBLIC_KEY,
      }),
    ),
  );
}

afterEach(removeFakePush);

describe("ReminderSync", () => {
  it("fecha o aviso ao abrir e ao voltar ao app, sem pedir permissão", async () => {
    serveAccount();
    const push = installFakePush();
    setMarker({ userId: USER_ID, state: "pending" });

    await renderWithRouter(<ReminderSync />);
    const [shown] = push.shown;
    await waitFor(() => {
      expect(shown?.close).toHaveBeenCalledTimes(1);
    });
    document.dispatchEvent(new Event("visibilitychange"));

    await waitFor(() => {
      expect(shown?.close).toHaveBeenCalledTimes(2);
    });
    expect(push.registration.getNotifications).toHaveBeenCalledWith({ tag: "reminder" });
    expect(push.notification.requestPermission).not.toHaveBeenCalled();
  });

  it("registra quando a permissão é concedida depois, pelo navegador", async () => {
    serveAccount();
    const sent = serveDeviceRegistration();
    const push = installFakePush();
    setMarker({ userId: USER_ID, state: "pending" });
    const { queryClient } = await renderWithRouter(<ReminderSync />);
    const invalidate = vi.spyOn(queryClient, "invalidateQueries");
    await waitFor(() => {
      expect(push.watchPermission).toHaveBeenCalled();
    });
    expect(sent).toEqual([]);

    push.changePermission("granted");

    await waitFor(() => {
      expect(sent).toMatchObject([{ activate: true }]);
    });
    await waitFor(() => {
      expect(invalidate).toHaveBeenCalled();
    });
  });
});

describe("sair da conta", () => {
  async function logOut() {
    server.use(http.post("/api/v1/auth/logout", ({ response }) => response(204).empty()));
    const { router } = await renderWithRouter(<LogoutButton />);
    await userEvent.setup().click(screen.getByRole("button", { name: "Sair" }));
    await waitFor(
      () => {
        expect(router.history.location.pathname).toBe("/login");
      },
      { timeout: 5_000 },
    );
  }

  it("desfaz a assinatura do aparelho", async () => {
    const push = installFakePush({ permission: "granted", subscribedWith: [1, 2, 3] });

    await logOut();

    expect(push.subscription()).toBeNull();
  });

  it.each([
    ["trava", () => new Promise<never>(() => undefined)],
    ["falha", () => Promise.reject(new Error("boom"))],
  ])("sai mesmo quando desfazer a assinatura %s", async (_case, unsubscribe) => {
    const push = installFakePush({ permission: "granted", subscribedWith: [1, 2, 3] });
    push.subscription()?.unsubscribe.mockImplementation(unsubscribe);

    await logOut();
  });
});

describe("toque no aviso com o app aberto", () => {
  it("navega pelo router, sem perder alterações não salvas", async () => {
    server.use(
      http.get("/api/v1/settings", ({ response }) => response(200).json(defaultSettings())),
    );
    const push = installFakePush();
    const { router } = await renderWithRouter(<SettingsForm />, { path: "/settings" });
    listenForReminderTaps((to) => void router.navigate({ to }));
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: /^Avançado/ }));
    await user.click(
      await screen.findByRole("switch", { name: "Tocar o termo ao abrir o cartão" }),
    );

    push.container.dispatchEvent(
      new MessageEvent("message", { data: { type: "OPEN_REMINDER", url: "/review" } }),
    );

    expect(await screen.findByText("Descartar alterações?")).toBeInTheDocument();
    expect(router.history.location.pathname).toBe("/settings");
  });
});
