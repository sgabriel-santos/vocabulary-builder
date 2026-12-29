import {
  createMemoryHistory,
  createRootRoute,
  createRouter,
  lazyRouteComponent,
  RouterProvider,
} from "@tanstack/react-router";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { OpeningError } from "@/components/feedback/OpeningScreen";
import { setOpenAnswer } from "@/features/review/open-answer";

import { listenForPreloadErrors } from "./preload-error";
import { reloadPage } from "./reload-page";

vi.mock("./reload-page");

/** O que o Vite faz: avisa e, com o evento cancelado, o `import()` resolve sem módulo. */
function failedImport(): Promise<{ default: () => null }> {
  const event = new Event("vite:preloadError", { cancelable: true }) as VitePreloadErrorEvent;
  event.payload = new Error("Failed to fetch dynamically imported module: /assets/review-a1.js");
  window.dispatchEvent(event);
  if (!event.defaultPrevented) return Promise.reject(event.payload);
  return Promise.resolve(undefined as never);
}

function openBrokenScreen() {
  const router = createRouter({
    routeTree: createRootRoute({
      component: lazyRouteComponent(failedImport),
      errorComponent: OpeningError,
    }),
    history: createMemoryHistory({ initialEntries: ["/"] }),
  });
  return render(<RouterProvider router={router} />);
}

let stop: () => void;

beforeEach(() => {
  sessionStorage.clear();
  vi.clearAllMocks();
  vi.spyOn(console, "error").mockImplementation(() => undefined);
  stop = listenForPreloadErrors();
});

afterEach(() => {
  stop();
  setOpenAnswer(false);
  vi.restoreAllMocks();
});

it("na segunda falha, mostra o erro e 'Tentar de novo' recarrega a página", async () => {
  const first = openBrokenScreen();
  await screen.findByRole("heading", { name: "O Nexo não respondeu" });
  expect(reloadPage).toHaveBeenCalledTimes(1);
  first.unmount();

  openBrokenScreen();
  await screen.findByRole("heading", { name: "O Nexo não respondeu" });
  expect(reloadPage).toHaveBeenCalledTimes(1);

  await userEvent.click(screen.getByRole("button", { name: "Tentar de novo" }));
  expect(reloadPage).toHaveBeenCalledTimes(2);
});

it("com uma resposta aberta, mostra o erro sem recarregar", async () => {
  setOpenAnswer(true);
  openBrokenScreen();

  await screen.findByRole("heading", { name: "O Nexo não respondeu" });
  expect(reloadPage).not.toHaveBeenCalled();
});
