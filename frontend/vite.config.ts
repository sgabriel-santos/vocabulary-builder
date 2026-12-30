/// <reference types="vitest/config" />
import { fileURLToPath, URL } from "node:url";

import { sentryVitePlugin } from "@sentry/bundler-plugins/vite";
import tailwindcss from "@tailwindcss/vite";
import { tanstackRouter } from "@tanstack/router-plugin/vite";
import react from "@vitejs/plugin-react";
import { defineConfig, loadEnv } from "vite";
import { VitePWA } from "vite-plugin-pwa";

// O .env fica na raiz do repositório (compartilhado com o backend).
const envDir = fileURLToPath(new URL("..", import.meta.url));

export default defineConfig(({ mode }) => {
  // Prefixo "" carrega todas as variáveis, mas só para este arquivo de config;
  // nada disso é exposto ao bundle do cliente.
  const env = loadEnv(mode, envDir, "");
  const apiPort = env.API_PORT ?? "8000";
  // Só o build de produção tem o token: os source maps sobem para o Sentry e são apagados.
  const sentryAuthToken = env.SENTRY_AUTH_TOKEN;

  return {
    plugins: [
      // O plugin do router precisa vir antes do react().
      tanstackRouter({ target: "react", autoCodeSplitting: true }),
      react(),
      tailwindcss(),
      VitePWA({
        registerType: "prompt",
        manifest: {
          name: "Nexo",
          short_name: "Nexo",
          lang: "pt-BR",
          display: "standalone",
          start_url: "/",
          theme_color: "#5B4BDB",
          background_color: "#F7F7FB",
          icons: [
            { src: "pwa-192x192.png", sizes: "192x192", type: "image/png" },
            { src: "pwa-512x512.png", sizes: "512x512", type: "image/png" },
            {
              src: "maskable-icon-512x512.png",
              sizes: "512x512",
              type: "image/png",
              purpose: "maskable",
            },
          ],
        },
        strategies: "injectManifest",
        srcDir: "src/sw",
        filename: "sw.ts",
        injectManifest: {
          globPatterns: ["**/*.{js,css,html,svg,png,ico,woff2,webmanifest}"],
          // Recortes de Hangul: baixados só quando a letra aparece (cache HTTP).
          globIgnores: ["**/ibm-plex-sans-kr-[0-9]*"],
        },
      }),
      // Por último, para ver o resultado dos demais.
      sentryAuthToken
        ? sentryVitePlugin({
            authToken: sentryAuthToken,
            ...(env.SENTRY_ORG && { org: env.SENTRY_ORG }),
            ...(env.SENTRY_PROJECT && { project: env.SENTRY_PROJECT }),
            ...(env.VITE_RELEASE && { release: { name: env.VITE_RELEASE } }),
            sourcemaps: { delete: true },
            telemetry: false,
          })
        : null,
    ],
    resolve: {
      alias: { "@": fileURLToPath(new URL("./src", import.meta.url)) },
    },
    build: {
      // "hidden": os arquivos não apontam para os mapas, que não são servidos.
      sourcemap: sentryAuthToken ? "hidden" : false,
      // Recorte de fonte embutido no CSS seria baixado mesmo sem a letra aparecer.
      assetsInlineLimit: (file: string) => (/\.woff2?$/.test(file) ? false : undefined),
    },
    server: {
      port: 5173,
      strictPort: true,
      // Mesma origem em dev: o navegador fala só com o Vite, que repassa /api.
      proxy: { "/api": `http://localhost:${apiPort}` },
    },
    test: {
      environment: "jsdom",
      // Fixa window.location.origin, usado como baseUrl do client da API.
      environmentOptions: { jsdom: { url: "http://localhost:5173" } },
      setupFiles: ["./src/test/setup.ts"],
      globals: true,
      // Com todos os arquivos em paralelo, o primeiro teste de cada um pode passar de 5 s.
      testTimeout: 15_000,
    },
  };
});
