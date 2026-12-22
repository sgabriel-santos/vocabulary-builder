import type { components } from "@/api/schema";

type Progress = components["schemas"]["ProgressResponse"];

export function days(count: number): string {
  return `${String(count)} ${count === 1 ? "dia" : "dias"}`;
}

/** Título e apoio do cartão da ofensiva (RF-008). */
export function streakText({
  situation,
  current_streak,
  best_streak,
}: Pick<Progress, "situation" | "current_streak" | "best_streak">) {
  const title = `${days(current_streak)} de ofensiva`;
  switch (situation) {
    case "studied_today":
      return { title, support: `Hoje já conta · recorde: ${days(best_streak)}` };
    case "pending_today":
      return { title, support: `Estude hoje para chegar a ${String(current_streak + 1)}` };
    case "new_record":
      return { title, support: "Novo recorde!" };
    case "broken":
      return { title: "Recomece hoje", support: `Recorde: ${days(best_streak)}` };
    case "never":
      return {
        title: "Comece sua ofensiva",
        support: "Uma revisão ou prática por dia já conta",
      };
  }
}
