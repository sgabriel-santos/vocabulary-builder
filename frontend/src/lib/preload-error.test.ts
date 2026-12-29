import { setOpenAnswer } from "@/features/review/open-answer";
import { setUnsavedSettings } from "@/features/settings/unsaved-settings";

import { reportChunkFailure } from "./monitoring";
import { chunkFailed, listenForPreloadErrors } from "./preload-error";
import { reloadPage } from "./reload-page";

vi.mock("./reload-page");
vi.mock("./monitoring");

function fail(file = "/assets/review-abc123.js") {
  const event = new Event("vite:preloadError", { cancelable: true }) as VitePreloadErrorEvent;
  event.payload = new Error(`Failed to fetch dynamically imported module: ${file}`);
  window.dispatchEvent(event);
  return event;
}

describe("arquivo do app que não carrega", () => {
  let stop: () => void;

  beforeEach(() => {
    sessionStorage.clear();
    vi.clearAllMocks();
    stop = listenForPreloadErrors();
  });

  afterEach(() => {
    stop();
    setOpenAnswer(false);
    setUnsavedSettings(false);
  });

  // Primeiro: os demais deixam `chunkFailed()` verdadeiro.
  it("sem a fonte coreana, relata e segue sem recarregar", () => {
    const event = fail("/assets/fonts-ko-abc123.css");

    expect(event.defaultPrevented).toBe(true);
    expect(reportChunkFailure).toHaveBeenCalledWith(event.payload);
    expect(reloadPage).not.toHaveBeenCalled();
    expect(chunkFailed()).toBe(false);

    fail();
    expect(reloadPage).toHaveBeenCalledTimes(1);
  });

  it("relata cada falha e recarrega uma vez só", () => {
    expect(fail().defaultPrevented).toBe(true);
    expect(fail().defaultPrevented).toBe(true);

    expect(reloadPage).toHaveBeenCalledTimes(1);
    expect(reportChunkFailure).toHaveBeenCalledTimes(2);
  });

  it.each([
    ["uma resposta aberta na revisão", setOpenAnswer],
    ["alteração não salva nas configurações", setUnsavedSettings],
  ])("não recarrega com %s", (_, protect) => {
    protect(true);

    fail();

    expect(reloadPage).not.toHaveBeenCalled();
  });
});
