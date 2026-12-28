import type { components } from "@/api/schema";
import { cn } from "@/lib/utils";

type AiUsage = components["schemas"]["AiUsageResponse"];

const DESCRIPTIONS = {
  normal: "A IA prepara seus termos, os áudios e a avaliação das frases. O uso zera todo dia.",
  daily_limit:
    "Você atingiu o limite diário de uso da IA. Seus termos novos ficam prontos a partir de amanhã.",
  paused: "Seus termos estão guardados e as revisões continuam.",
};

/** RF-009: o uso do dia em porcentagem, sem valores em dólar. */
export function AiUsageCard({ usage }: { usage: AiUsage }) {
  const paused = usage.block === "paused";
  const percent = usage.percent ?? 0;
  return (
    <div className="flex flex-col gap-1.5">
      <div className="flex flex-wrap justify-between gap-x-3 text-[0.9375rem]">
        <b>{paused ? "IA em pausa" : "Uso de IA hoje"}</b>
        {!paused && <span className="text-muted-foreground">{percent}%</span>}
      </div>
      {!paused && (
        <div aria-hidden="true" className="bg-muted h-2.5 overflow-hidden rounded-full">
          {percent > 0 && (
            <div
              data-testid="ai-usage-bar"
              className={cn(
                "h-full min-w-2.5 rounded-full",
                percent >= 100 ? "bg-danger" : "bg-primary",
              )}
              style={{ width: `${String(percent)}%` }}
            />
          )}
        </div>
      )}
      <span className="text-muted-foreground text-[0.8125rem]">
        {DESCRIPTIONS[usage.block ?? "normal"]}
      </span>
    </div>
  );
}
