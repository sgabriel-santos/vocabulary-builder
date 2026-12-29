import { act, render, screen } from "@testing-library/react";

import { ApiError } from "@/api/client";
import { Toaster } from "@/components/ui/sonner";

import { toastRequestError } from "./toast-error";

const error = (code: string) => new ApiError(409, { detail: { code } });

describe("toastRequestError", () => {
  it.each([
    ["daily_limit_reached", "Você atingiu o limite diário de uso da IA", "Tente de novo amanhã."],
    ["ai_paused", "A IA está em pausa por enquanto", "Tente de novo mais tarde."],
  ])("%s vira um aviso amarelo", async (code, title, description) => {
    render(<Toaster />);

    act(() => {
      toastRequestError(error(code));
    });

    expect(await screen.findByText(title)).toBeInTheDocument();
    expect(screen.getByText(description)).toBeInTheDocument();
    expect(screen.getByText(title).closest("[data-sonner-toast]")).toHaveAttribute(
      "data-type",
      "warning",
    );
  });
});
