import { setOpenAnswer } from "@/features/review/open-answer";
import { setUnsavedSettings } from "@/features/settings/unsaved-settings";

import { listenForPreloadErrors } from "./preload-error";

function fail() {
  const event = new Event("vite:preloadError", { cancelable: true });
  window.dispatchEvent(event);
  return event;
}

describe("arquivo do app que não carrega", () => {
  const reload = vi.fn();
  let stop: () => void;

  beforeEach(() => {
    sessionStorage.clear();
    reload.mockClear();
    stop = listenForPreloadErrors(reload);
  });

  afterEach(() => {
    stop();
    setOpenAnswer(false);
    setUnsavedSettings(false);
  });

  it("recarrega uma vez só", () => {
    expect(fail().defaultPrevented).toBe(true);
    expect(fail().defaultPrevented).toBe(true);

    expect(reload).toHaveBeenCalledTimes(1);
  });

  it.each([
    ["uma resposta aberta na revisão", setOpenAnswer],
    ["alteração não salva nas configurações", setUnsavedSettings],
  ])("não recarrega com %s", (_, protect) => {
    protect(true);

    fail();

    expect(reload).not.toHaveBeenCalled();
  });
});
