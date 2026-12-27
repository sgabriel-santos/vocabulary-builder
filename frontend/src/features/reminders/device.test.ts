import { apiError, http } from "@/test/handlers";
import {
  installFakePush,
  PUBLIC_KEY,
  removeFakePush,
  serveDeviceRegistration,
  USER_ID,
} from "@/test/push";
import { server } from "@/test/server";

import {
  activateDevice,
  cancelActivation,
  deviceStatus,
  registerDevice,
  syncDevice,
  unsubscribeOnLogout,
} from "./device";
import { getMarker, markOffered, setMarker, wasOffered } from "./marker";

const publicKey = () => Promise.resolve(PUBLIC_KEY);

afterEach(removeFakePush);

describe("activateDevice", () => {
  it("registra o aparelho e liga os lembretes quando a permissão é concedida", async () => {
    const push = installFakePush({ permission: "granted" });
    const sent = serveDeviceRegistration();

    const result = activateDevice(USER_ID, PUBLIC_KEY);
    // O pedido do sistema sai no mesmo toque, sem nenhum await antes.
    expect(push.notification.requestPermission).toHaveBeenCalled();

    await expect(result).resolves.toBe("active");
    expect(sent).toEqual([
      {
        endpoint: "https://fcm.googleapis.com/1-2-3",
        p256dh: "p256dh",
        auth: "auth",
        activate: true,
      },
    ]);
    expect(getMarker()).toEqual({ userId: USER_ID, state: "active" });
  });

  it("apaga o marcador quando a permissão é negada", async () => {
    installFakePush({ permission: "denied" });

    await expect(activateDevice(USER_ID, PUBLIC_KEY)).resolves.toBe("denied");
    expect(getMarker()).toBeNull();
  });

  it("mantém o marcador pendente quando o pedido fica sem resposta", async () => {
    installFakePush({ permission: "default" });

    await expect(activateDevice(USER_ID, PUBLIC_KEY)).resolves.toBe("dismissed");
    expect(getMarker()).toEqual({ userId: USER_ID, state: "pending" });
  });

  it("falha quando o registro falha, para tentar de novo na próxima abertura", async () => {
    installFakePush({ permission: "granted" });
    server.use(
      http.put("/api/v1/reminders/device", ({ response }) =>
        response.untyped(apiError(500, "boom")),
      ),
    );

    await expect(activateDevice(USER_ID, PUBLIC_KEY)).resolves.toBe("failed");
    expect(getMarker()).toEqual({ userId: USER_ID, state: "pending" });
  });

  it('não registra nada depois de "Agora não" com o pedido aberto', async () => {
    const push = installFakePush();
    let answer: (permission: NotificationPermission) => void = () => undefined;
    push.notification.requestPermission.mockReturnValue(
      new Promise((resolve) => {
        answer = resolve;
      }),
    );

    const result = activateDevice(USER_ID, PUBLIC_KEY);
    cancelActivation();
    answer("granted");

    await expect(result).resolves.toBe("dismissed");
    expect(getMarker()).toBeNull();
    push.notification.permission = "granted";
    await expect(syncDevice(USER_ID, publicKey)).resolves.toBe(false);
    expect(push.pushManager.subscribe).not.toHaveBeenCalled();
  });

  it('"Agora não" durante a assinatura não envia o registro', async () => {
    const push = installFakePush({ permission: "granted" });
    const sent = serveDeviceRegistration();
    push.pushManager.getSubscription.mockImplementation(() => {
      cancelActivation();
      return Promise.resolve(null);
    });

    await expect(activateDevice(USER_ID, PUBLIC_KEY)).resolves.toBe("dismissed");
    expect(sent).toEqual([]);
    expect(getMarker()).toBeNull();
  });

  it('"Agora não" aborta o envio em andamento', async () => {
    installFakePush({ permission: "granted" });
    let request: Request | undefined;
    server.use(
      http.put("/api/v1/reminders/device", async (info) => {
        request = info.request;
        await new Promise(() => undefined);
        return info.response.untyped(new Response(null, { status: 500 }));
      }),
    );

    const result = activateDevice(USER_ID, PUBLIC_KEY);
    await vi.waitFor(() => {
      expect(request).toBeDefined();
    });
    cancelActivation();

    await expect(result).resolves.toBe("dismissed");
    expect(getMarker()).toBeNull();
  });

  it("uma assinatura travada falha no prazo e libera a fila", async () => {
    vi.useFakeTimers({ toFake: ["setTimeout", "clearTimeout"] });
    try {
      const push = installFakePush({ permission: "granted" });
      const sent = serveDeviceRegistration();
      push.pushManager.subscribe.mockReturnValueOnce(new Promise(() => undefined));

      const stuck = activateDevice(USER_ID, PUBLIC_KEY);
      await vi.advanceTimersByTimeAsync(20_000);
      await expect(stuck).resolves.toBe("failed");
      vi.useRealTimers();

      await expect(activateDevice(USER_ID, PUBLIC_KEY)).resolves.toBe("active");
      expect(sent).toHaveLength(1);
    } finally {
      vi.useRealTimers();
    }
  });

  it("não registra nada se a conta saiu com o pedido do sistema aberto", async () => {
    const push = installFakePush();
    const sent = serveDeviceRegistration();
    let answer: (permission: NotificationPermission) => void = () => undefined;
    push.notification.requestPermission.mockReturnValue(
      new Promise((resolve) => {
        answer = resolve;
      }),
    );

    const result = activateDevice(USER_ID, PUBLIC_KEY);
    await unsubscribeOnLogout();
    answer("granted");

    await expect(result).resolves.toBe("dismissed");
    expect(sent).toEqual([]);
    expect(push.pushManager.subscribe).not.toHaveBeenCalled();
    // O aceite continua valendo quando a mesma conta voltar.
    expect(getMarker()).toEqual({ userId: USER_ID, state: "pending" });
  });
});

describe("syncDevice", () => {
  it("registra e liga com a permissão concedida depois do aceite", async () => {
    installFakePush({ permission: "granted" });
    const sent = serveDeviceRegistration();
    setMarker({ userId: USER_ID, state: "pending" });

    await expect(syncDevice(USER_ID, publicKey)).resolves.toBe(true);

    expect(sent).toMatchObject([{ activate: true }]);
    expect(getMarker()).toEqual({ userId: USER_ID, state: "active" });
  });

  it("renova o registro da mesma conta sem religar os lembretes", async () => {
    const push = installFakePush({ permission: "granted", subscribedWith: [1, 2, 3] });
    const sent = serveDeviceRegistration();
    setMarker({ userId: USER_ID, state: "active" });

    await expect(syncDevice(USER_ID, publicKey)).resolves.toBe(false);

    expect(sent).toMatchObject([{ activate: false }]);
    expect(push.pushManager.subscribe).not.toHaveBeenCalled();
  });

  it("desfaz a assinatura de outra conta e mantém o marcador", async () => {
    const push = installFakePush({ permission: "granted", subscribedWith: [1, 2, 3] });
    const sent = serveDeviceRegistration();
    setMarker({ userId: "other", state: "active" });

    await syncDevice(USER_ID, publicKey);

    expect(push.subscription()).toBeNull();
    expect(getMarker()).toEqual({ userId: "other", state: "active" });
    expect(sent).toEqual([]);
  });

  it.each(["default", "denied"] as const)("não faz nada com a permissão %s", async (permission) => {
    const push = installFakePush({ permission, subscribedWith: [1, 2, 3] });
    setMarker({ userId: USER_ID, state: "pending" });

    await syncDevice(USER_ID, publicKey);

    expect(push.subscription()).not.toBeNull();
    expect(push.pushManager.subscribe).not.toHaveBeenCalled();
  });

  it.each([
    ["sem marcador", null],
    ["lixo", "{nope"],
    ["outro formato", '{"userId": 1, "state": "active"}'],
  ])("não faz nada com o armazenamento %s", async (_case, stored) => {
    const push = installFakePush({ permission: "granted" });
    if (stored) localStorage.setItem("reminders:accepted", stored);

    await syncDevice(USER_ID, publicKey);

    expect(push.pushManager.subscribe).not.toHaveBeenCalled();
  });

  it("não registra sem chave pública", async () => {
    const push = installFakePush({ permission: "granted" });
    setMarker({ userId: USER_ID, state: "pending" });

    await syncDevice(USER_ID, () => Promise.resolve(null));

    expect(push.pushManager.subscribe).not.toHaveBeenCalled();
  });

  it("não liga se os lembretes foram recusados esperando a chave pública", async () => {
    installFakePush({ permission: "granted" });
    const sent = serveDeviceRegistration();
    setMarker({ userId: USER_ID, state: "pending" });

    const result = syncDevice(USER_ID, () => {
      cancelActivation();
      return publicKey();
    });

    await expect(result).resolves.toBe(false);
    expect(sent).toEqual([]);
    expect(getMarker()).toBeNull();
  });

  it("não registra se a conta saiu esperando a chave pública", async () => {
    const push = installFakePush({ permission: "granted" });
    const sent = serveDeviceRegistration();
    setMarker({ userId: USER_ID, state: "pending" });

    const result = syncDevice(USER_ID, async () => {
      await unsubscribeOnLogout();
      return PUBLIC_KEY;
    });

    await expect(result).resolves.toBe(false);
    expect(sent).toEqual([]);
    expect(push.pushManager.subscribe).not.toHaveBeenCalled();
  });
});

describe("registerDevice", () => {
  it("refaz a assinatura quando a chave VAPID muda", async () => {
    const push = installFakePush({ permission: "granted", subscribedWith: [9, 9, 9] });
    const sent = serveDeviceRegistration();
    const old = push.subscription();

    await registerDevice(PUBLIC_KEY, false);

    expect(old?.unsubscribe).toHaveBeenCalled();
    expect(sent).toMatchObject([{ endpoint: "https://fcm.googleapis.com/1-2-3" }]);
  });

  it("não envia o registro se a conta saiu no meio do caminho", async () => {
    const push = installFakePush({ permission: "granted" });
    const sent = serveDeviceRegistration();

    const registration = registerDevice(PUBLIC_KEY, false);
    await unsubscribeOnLogout();

    await expect(registration).rejects.toThrow();
    expect(sent).toEqual([]);
    expect(push.subscription()).toBeNull();
  });
});

describe("deviceStatus", () => {
  const IPAD = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) Safari/605.1.15";

  it("reconhece o computador", async () => {
    installFakePush({ userAgent: "Mozilla/5.0 (X11; Linux x86_64) Chrome/140" });

    await expect(deviceStatus(USER_ID)).resolves.toBe("computer");
  });

  it("trata o Mac com toque como iPad", async () => {
    installFakePush({ userAgent: IPAD });
    Object.defineProperty(navigator, "maxTouchPoints", { configurable: true, value: 5 });

    await expect(deviceStatus(USER_ID)).resolves.toBe("inactive");
    Reflect.deleteProperty(navigator, "maxTouchPoints");
  });

  it("reconhece o celular sem suporte", async () => {
    vi.spyOn(navigator, "userAgent", "get").mockReturnValue("Mozilla/5.0 (Linux; Android 15)");

    await expect(deviceStatus(USER_ID)).resolves.toBe("unsupported");
  });

  it("reconhece a permissão bloqueada", async () => {
    installFakePush({ permission: "denied" });

    await expect(deviceStatus(USER_ID)).resolves.toBe("blocked");
  });

  it.each([
    ["active", "granted", USER_ID, [1, 2, 3]],
    ["inactive", "granted", "other", [1, 2, 3]],
    ["inactive", "granted", USER_ID, undefined],
    ["inactive", "default", USER_ID, [1, 2, 3]],
  ] as const)("devolve %s (permissão %s)", async (expected, permission, userId, key) => {
    installFakePush({ permission, subscribedWith: key && [...key] });
    setMarker({ userId, state: "active" });

    await expect(deviceStatus(USER_ID)).resolves.toBe(expected);
  });
});

describe("ofertas neste aparelho", () => {
  afterEach(() => {
    localStorage.clear();
  });

  it("lembra por conta quem já viu a oferta", () => {
    markOffered(USER_ID);
    markOffered(USER_ID);

    expect(wasOffered(USER_ID)).toBe(true);
    expect(wasOffered("other")).toBe(false);
    expect(localStorage.getItem("reminders:offered")).toBe('["user-1"]');
  });

  it("trata um valor inválido como vazio", () => {
    localStorage.setItem("reminders:offered", '{"a":1}');

    expect(wasOffered(USER_ID)).toBe(false);
  });
});
