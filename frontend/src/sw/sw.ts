/// <reference lib="webworker" />
import {
  cleanupOutdatedCaches,
  createHandlerBoundToURL,
  precacheAndRoute,
  type PrecacheEntry,
} from "workbox-precaching";
import { NavigationRoute, registerRoute } from "workbox-routing";

import { openReminder, showReminder } from "./reminder";

declare const self: ServiceWorkerGlobalScope & { __WB_MANIFEST: (PrecacheEntry | string)[] };

// Enviada pelo useRegisterSW ao tocar em "Atualizar"; sem skipWaiting automático.
self.addEventListener("message", (event) => {
  if ((event.data as { type?: unknown } | null)?.type === "SKIP_WAITING") void self.skipWaiting();
});

precacheAndRoute(self.__WB_MANIFEST);
cleanupOutdatedCaches();
// A API nunca é servida pelo service worker (offline fora do escopo).
registerRoute(
  new NavigationRoute(createHandlerBoundToURL("index.html"), { denylist: [/^\/api\//] }),
);

self.addEventListener("push", (event) => {
  event.waitUntil(showReminder(self, event.data));
});

self.addEventListener("notificationclick", (event) => {
  event.waitUntil(openReminder(self, event.notification));
});
