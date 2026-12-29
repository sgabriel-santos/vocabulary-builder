import { render, screen } from "@testing-library/react";

import { emptyProgress } from "@/test/handlers";
import { renderWithRouter } from "@/test/render";

import { GoalBar } from "./GoalBar";
import { StreakCard } from "./StreakCard";
import { streakText } from "./streak-text";
import { WeekStrip } from "./WeekStrip";

describe("streakText", () => {
  it.each([
    ["studied_today", 12, 21, "12 dias de ofensiva", "Hoje já conta · recorde: 21 dias"],
    ["studied_today", 1, 1, "1 dia de ofensiva", "Hoje já conta · recorde: 1 dia"],
    ["pending_today", 12, 21, "12 dias de ofensiva", "Estude hoje para chegar a 13"],
    ["pending_today", 1, 21, "1 dia de ofensiva", "Estude hoje para chegar a 2"],
    ["broken", 0, 21, "Recomece hoje", "Recorde: 21 dias"],
    ["broken", 0, 1, "Recomece hoje", "Recorde: 1 dia"],
    ["never", 0, 0, "Comece sua ofensiva", "Uma revisão ou prática por dia já conta"],
    ["new_record", 22, 22, "22 dias de ofensiva", "Novo recorde!"],
    ["new_record", 1, 1, "1 dia de ofensiva", "Novo recorde!"],
  ] as const)("%s com %i dias", (situation, current_streak, best_streak, title, support) => {
    expect(streakText({ situation, current_streak, best_streak })).toEqual({ title, support });
  });
});

describe("WeekStrip", () => {
  const { week } = emptyProgress();

  it("diz a data e a situação de cada dia, com hoje tracejado", () => {
    const pending = week.map((day) => ({ ...day, studied: day.date === "2026-12-22" }));
    render(<WeekStrip week={pending} today="2026-12-23" />);

    const items = screen.getAllByRole("listitem");
    expect(items).toHaveLength(7);
    expect(items[0]).toHaveTextContent("terça-feira, 22 de dezembro: estudado");
    expect(items[1]).toHaveTextContent("Hoje, quarta-feira, 23 de dezembro: não estudado");
    expect(items[1]).toHaveAttribute("aria-current", "date");
    expect(items[1]?.lastElementChild).toHaveClass("border-dashed");
    expect(items[2]).toHaveTextContent("quinta-feira, 24 de dezembro: por vir");
  });

  it("marca hoje como estudado sem o tracejado", () => {
    const studied = week.map((day) => ({ ...day, studied: day.date === "2026-12-22" }));
    render(<WeekStrip week={studied} today="2026-12-22" />);

    const today = screen.getAllByRole("listitem")[0];
    expect(today).toHaveTextContent("Hoje, terça-feira, 22 de dezembro: estudado");
    expect(today?.lastElementChild).not.toHaveClass("border-dashed");
  });

  it("troca a letra de hoje por Hoje", () => {
    render(<WeekStrip week={week} today="2026-12-22" />);

    expect(screen.getAllByText("Hoje")).toHaveLength(1);
  });
});

describe("GoalBar", () => {
  it("é uma barra de progresso com os cartões feitos", () => {
    render(<GoalBar done={8} total={12} />);

    const bar = screen.getByRole("progressbar", { name: "Meta de hoje" });
    expect(bar).toHaveAttribute("aria-valuenow", "8");
    expect(bar).toHaveAttribute("aria-valuemax", "12");
    expect(screen.getByText("8 de 12 cartões")).toBeInTheDocument();
  });

  it("não aparece sem cartões no dia", () => {
    const { container } = render(<GoalBar done={0} total={0} />);

    expect(container).toBeEmptyDOMElement();
  });
});

describe("StreakCard", () => {
  it("leva ao calendário", async () => {
    await renderWithRouter(<StreakCard progress={emptyProgress()} />);

    expect(
      screen.getByRole("link", { name: /Comece sua ofensiva.*Ver calendário/ }),
    ).toHaveAttribute("href", "/streak");
  });
});
