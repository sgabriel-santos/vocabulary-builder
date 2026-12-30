import { $api } from "@/api/client";
import { isPhoneOrTablet } from "@/features/reminders/device";

// Resultado do teste do login no app instalado (T-001, 2026-12-28).
const WORKS_INSTALLED = { android: true, desktop: true };

function worksHere(): boolean {
  if (!window.matchMedia("(display-mode: standalone)").matches) return true;
  if (navigator.userAgent.includes("Android")) return WORKS_INSTALLED.android;
  // Instalado no iPhone ou no iPad, nunca: os cookies não voltam para o app (ADR 0003).
  return !isPhoneOrTablet() && WORKS_INSTALLED.desktop;
}

/** Falso enquanto a resposta não chega: o botão não aparece para sumir depois. */
export function useGoogleAvailable(): boolean {
  const options = $api.useQuery("get", "/api/v1/auth/options");
  return (options.data?.google ?? false) && worksHere();
}
