import { openReminder, showReminder, type ReminderScope } from "./reminder";

function fakeWindow({ focused = false, focusFails = false } = {}) {
  return {
    focused,
    focus: vi.fn(() => (focusFails ? Promise.reject(new Error("not allowed")) : Promise.resolve())),
    postMessage: vi.fn(),
  };
}

function fakeScope(windows: ReturnType<typeof fakeWindow>[] = []) {
  const openWindow = vi.fn(() => Promise.resolve(null));
  const showNotification = vi.fn(() => Promise.resolve());
  const sw = {
    clients: { matchAll: () => Promise.resolve(windows), openWindow },
    registration: { showNotification },
  } as unknown as ReminderScope;
  return { sw, openWindow, showNotification };
}

const pushData = (value: unknown) => ({ json: () => value }) as unknown as PushMessageData;

const brokenData = {
  json: () => {
    throw new SyntaxError("not json");
  },
} as unknown as PushMessageData;

const tapped = (data: unknown) => {
  const close = vi.fn();
  return { notification: { data, close } as unknown as Notification, close };
};

const message = { title: "Hora de revisar", body: "3 cartões esperando.", url: "/review" };

describe("showReminder", () => {
  it("não mostra quando há uma janela em foco", async () => {
    const { sw, showNotification } = fakeScope([fakeWindow(), fakeWindow({ focused: true })]);

    await showReminder(sw, pushData(message));

    expect(showNotification).not.toHaveBeenCalled();
  });

  it.each([
    ["em segundo plano", [fakeWindow()]],
    ["sem janela", []],
  ])("mostra com o app %s", async (_case, windows) => {
    const { sw, showNotification } = fakeScope(windows);

    await showReminder(sw, pushData(message));

    expect(showNotification).toHaveBeenCalledWith("Hora de revisar", {
      body: "3 cartões esperando.",
      lang: "pt-BR",
      icon: "/pwa-192x192.png",
      badge: "/notification-badge-96x96.png",
      tag: "reminder",
      renotify: true,
      data: { url: "/review" },
    });
  });

  it.each([
    ["sem dados", null],
    ["que não é JSON", brokenData],
    ["sem título", pushData({ body: "x" })],
    ["nulo", pushData(null)],
  ])("usa o texto padrão com um corpo %s", async (_case, data) => {
    const { sw, showNotification } = fakeScope();

    await showReminder(sw, data);

    expect(showNotification).toHaveBeenCalledWith(
      "Nexo",
      expect.objectContaining({ body: "Veja por onde continuar.", data: { url: "/" } }),
    );
  });

  it("troca um destino desconhecido pelo início", async () => {
    const { sw, showNotification } = fakeScope();

    await showReminder(sw, pushData({ ...message, url: "https://example.com" }));

    expect(showNotification).toHaveBeenCalledWith(
      "Hora de revisar",
      expect.objectContaining({ data: { url: "/" } }),
    );
  });
});

describe("openReminder", () => {
  it("foca a janela aberta e pede a navegação", async () => {
    const open = fakeWindow();
    const { sw, openWindow } = fakeScope([open]);
    const { notification, close } = tapped({ url: "/practice" });

    await openReminder(sw, notification);

    expect(close).toHaveBeenCalled();
    expect(open.focus).toHaveBeenCalled();
    expect(open.postMessage).toHaveBeenCalledWith({ type: "OPEN_REMINDER", url: "/practice" });
    expect(openWindow).not.toHaveBeenCalled();
  });

  it("abre uma janela quando não há nenhuma", async () => {
    const { sw, openWindow } = fakeScope();

    await openReminder(sw, tapped({ url: "/capture" }).notification);

    expect(openWindow).toHaveBeenCalledWith("/capture");
  });

  it("abre outra janela quando o foco é recusado", async () => {
    const open = fakeWindow({ focusFails: true });
    const { sw, openWindow } = fakeScope([open]);

    await openReminder(sw, tapped(null).notification);

    expect(open.postMessage).not.toHaveBeenCalled();
    expect(openWindow).toHaveBeenCalledWith("/");
  });
});
