import { QueryClientProvider } from "@tanstack/react-query";
import { RouterProvider } from "@tanstack/react-router";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";

import { queryClient } from "@/api/query-client";
import { listenForReminderTaps } from "@/features/reminders/open-reminder";
import { initMonitoring, reactErrorHandlers } from "@/lib/monitoring";
import { listenForPreloadErrors } from "@/lib/preload-error";
import { router } from "@/router";

import "./index.css";

initMonitoring(router);
// Antes do primeiro `import()`.
listenForPreloadErrors();

void import("./fonts-ko.css");

// No módulo, e não num efeito, para não perder a mensagem enquanto o app carrega.
listenForReminderTaps((to) => void router.navigate({ to }));

const rootElement = document.getElementById("root");
if (!rootElement) throw new Error("Elemento #root não encontrado");

createRoot(rootElement, reactErrorHandlers).render(
  <StrictMode>
    <QueryClientProvider client={queryClient}>
      <RouterProvider router={router} />
    </QueryClientProvider>
  </StrictMode>,
);
