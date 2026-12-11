import { fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";

import { AttemptForm } from "./AttemptForm";

function Harness({
  onSubmit,
  pending = false,
  error,
  retryable,
}: {
  onSubmit: () => void;
  pending?: boolean;
  error?: string;
  retryable?: boolean;
}) {
  const [text, setText] = useState("");
  return (
    <AttemptForm
      text={text}
      onTextChange={setText}
      onSubmit={onSubmit}
      pending={pending}
      error={error}
      retryable={retryable}
    />
  );
}

describe("AttemptForm", () => {
  it("mostra a orientação e desativa 'Enviar' com o campo vazio, sem mensagem de erro", () => {
    render(<Harness onSubmit={vi.fn()} />);

    expect(
      screen.getByText("Escreva até 2 frases em inglês usando os termos."),
    ).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Enviar" })).toBeDisabled();
    expect(screen.queryByText("Escreva de 1 a 400 caracteres")).not.toBeInTheDocument();
  });

  it("só espaços não pode ser enviado", async () => {
    render(<Harness onSubmit={vi.fn()} />);

    await userEvent.setup().type(screen.getByLabelText("Sua frase"), "   ");

    expect(screen.getByRole("button", { name: "Enviar" })).toBeDisabled();
    expect(screen.getByText("Escreva de 1 a 400 caracteres")).toBeInTheDocument();
  });

  it("acima de 400 caracteres desativa o envio com a mensagem", async () => {
    render(<Harness onSubmit={vi.fn()} />);
    const user = userEvent.setup();
    const field = screen.getByLabelText("Sua frase");

    await user.click(field);
    await user.paste("a".repeat(401));

    expect(screen.getByRole("button", { name: "Enviar" })).toBeDisabled();
    expect(screen.getByText("Escreva de 1 a 400 caracteres")).toBeInTheDocument();
    expect(field).toHaveAttribute("aria-invalid", "true");
    expect(screen.getByText("401/400")).toBeInTheDocument();
  });

  it("400 caracteres com espaços nas pontas podem ser enviados", async () => {
    const onSubmit = vi.fn();
    render(<Harness onSubmit={onSubmit} />);
    const user = userEvent.setup();

    await user.click(screen.getByLabelText("Sua frase"));
    await user.paste(`  ${"a".repeat(400)}  `);
    await user.click(screen.getByRole("button", { name: "Enviar" }));

    expect(onSubmit).toHaveBeenCalledTimes(1);
  });

  it("durante o envio mostra 'Avaliando sua frase…' e bloqueia o campo", () => {
    render(
      <AttemptForm
        text="I gave up."
        onTextChange={vi.fn()}
        onSubmit={vi.fn()}
        pending
        error={undefined}
      />,
    );

    expect(screen.getByRole("status")).toHaveTextContent("Avaliando sua frase…");
    expect(screen.getByLabelText("Sua frase")).toBeDisabled();
    expect(screen.getByRole("button", { name: "Enviar" })).toBeDisabled();
  });

  it("mostra o erro do envio", () => {
    render(<Harness onSubmit={vi.fn()} error="Não foi possível avaliar agora. Tente de novo." />);

    expect(screen.getByRole("alert")).toHaveTextContent(
      "Não foi possível avaliar agora. Tente de novo.",
    );
  });

  it("sem `retryable`, o erro não oferece 'Tentar de novo'", () => {
    render(
      <Harness onSubmit={vi.fn()} error="Limite diário de IA atingido. A prática volta amanhã." />,
    );

    expect(screen.queryByRole("button", { name: "Tentar de novo" })).not.toBeInTheDocument();
  });

  it("com `retryable`, 'Tentar de novo' reenvia o texto digitado", async () => {
    const onSubmit = vi.fn();
    const user = userEvent.setup();
    render(
      <Harness
        onSubmit={onSubmit}
        error="Não foi possível avaliar agora. Tente de novo."
        retryable
      />,
    );
    await user.type(screen.getByLabelText("Sua frase"), "I gave up");

    await user.click(screen.getByRole("button", { name: "Tentar de novo" }));

    expect(onSubmit).toHaveBeenCalledTimes(1);
  });
});

describe("AttemptForm com teclado coreano", () => {
  it("conta uma sílaba hangul como 1 caractere", async () => {
    render(<Harness onSubmit={vi.fn()} />);
    await userEvent.type(screen.getByRole("textbox"), "사");
    expect(screen.getByText("1/400")).toBeInTheDocument();
  });

  it("Enter durante a composição IME não envia nem age por padrão", async () => {
    const onSubmit = vi.fn();
    render(<Harness onSubmit={onSubmit} />);
    const field = screen.getByRole("textbox");
    await userEvent.type(field, "사과");

    expect(fireEvent.keyDown(field, { key: "Enter", isComposing: true })).toBe(false);
    expect(fireEvent.keyDown(field, { key: "Enter", keyCode: 229 })).toBe(false);
    expect(fireEvent.keyDown(field, { key: "Enter" })).toBe(true);
    expect(onSubmit).not.toHaveBeenCalled();
  });
});
