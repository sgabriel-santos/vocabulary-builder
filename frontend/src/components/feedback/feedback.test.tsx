import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { BookOpen, Check } from "lucide-react";

import { EmptyState } from "./EmptyState";
import { ErrorState } from "./ErrorState";
import { Notice } from "./Notice";
import { CardSkeleton, DetailSkeleton, ListSkeleton } from "./skeletons";
import { StatusPill } from "./StatusPill";

describe("EmptyState", () => {
  it("mostra o título como cabeçalho, a descrição e as ações", () => {
    render(
      <EmptyState
        icon={BookOpen}
        title="Seu vocabulário começa aqui"
        description="Anote palavras."
        actions={<button type="button">Adicionar termo</button>}
      />,
    );

    expect(
      screen.getByRole("heading", { name: "Seu vocabulário começa aqui" }),
    ).toBeInTheDocument();
    expect(screen.getByText("Anote palavras.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Adicionar termo" })).toBeInTheDocument();
  });
});

describe("ErrorState", () => {
  it("anuncia a falha e permite tentar de novo", async () => {
    const onRetry = vi.fn();
    render(<ErrorState what="os termos" onRetry={onRetry} />);

    expect(screen.getByRole("alert")).toHaveTextContent("Verifique sua conexão e tente de novo.");
    expect(
      screen.getByRole("heading", { name: "Não foi possível carregar os termos." }),
    ).toBeInTheDocument();
    await userEvent.setup().click(screen.getByRole("button", { name: "Tentar de novo" }));
    expect(onRetry).toHaveBeenCalledOnce();
  });
});

describe("Notice", () => {
  it.each(["info", "warning"] as const)("usa status no tom %s", (tone) => {
    render(<Notice tone={tone} title="Aviso" />);

    expect(screen.getByRole("status")).toHaveTextContent("Aviso");
  });

  it("usa alert no tom danger e mostra a ação", () => {
    render(
      <Notice
        tone="danger"
        title="Falhou"
        description="Detalhe."
        action={<button type="button">Gerar de novo</button>}
      />,
    );

    expect(screen.getByRole("alert")).toHaveTextContent("Detalhe.");
    expect(screen.getByRole("button", { name: "Gerar de novo" })).toBeInTheDocument();
  });
});

describe("StatusPill", () => {
  it("sempre traz texto, com o ícone oculto", () => {
    const { container } = render(
      <StatusPill tone="success" icon={Check}>
        Pronto
      </StatusPill>,
    );

    expect(screen.getByText("Pronto")).toBeInTheDocument();
    expect(container.querySelector("svg")).toHaveAttribute("aria-hidden", "true");
  });
});

describe("esqueletos", () => {
  it.each([ListSkeleton, DetailSkeleton, CardSkeleton])("%o anuncia o carregamento", (Skeleton) => {
    render(<Skeleton />);

    expect(screen.getByRole("status")).toHaveTextContent("Carregando…");
  });
});
