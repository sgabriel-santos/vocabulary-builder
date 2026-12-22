import { Link } from "@tanstack/react-router";
import { CheckIcon, PlusIcon, StarIcon, UploadIcon } from "lucide-react";

import type { components } from "@/api/schema";
import { EmptyState } from "@/components/feedback/EmptyState";
import { CardsIcon, PencilIcon } from "@/components/icons";
import { buttonVariants } from "@/components/ui/button";

import { ContinueButton } from "./ContinueButton";
import { cards, tomorrowCards } from "./forecast";

type Summary = components["schemas"]["SessionSummarySchema"];

const primary = buttonVariants({ size: "lg" });
const secondary = buttonVariants({ variant: "outline", size: "lg" });

function forecast(count: number): string {
  if (count === 0) return "Amanhã não volta nenhum.";
  return count === 1 ? "Amanhã volta cerca de 1." : `Amanhã voltam cerca de ${String(count)}.`;
}

function content(summary: Summary) {
  if (!summary.has_any_card) {
    return (
      <EmptyState
        icon={CardsIcon}
        badge={PlusIcon}
        title="Nenhum cartão para revisar ainda"
        description="Cada termo que você adiciona vira um cartão assim que a IA termina de prepará-lo."
        actions={
          <>
            <Link to="/capture" className={primary}>
              <PlusIcon aria-hidden="true" />
              Adicionar termo
            </Link>
            <Link to="/import" className={secondary}>
              <UploadIcon aria-hidden="true" className="text-primary" />
              Importar uma lista
            </Link>
          </>
        }
      />
    );
  }

  const { done, beyond } = summary.goal;
  if (beyond > 0) {
    return (
      <EmptyState
        tone="success"
        icon={CheckIcon}
        badge={PlusIcon}
        title="Limite de hoje atingido"
        description={`Ainda há ${cards(beyond)} esperando: pode parar aqui ou continuar.`}
        actions={
          <>
            <ContinueButton remaining={beyond} />
            <Link to="/" className={secondary}>
              Parar por hoje
            </Link>
          </>
        }
      />
    );
  }

  const made =
    done === 0
      ? "Não há cartões para hoje."
      : `Você já fez ${done === 1 ? "o cartão" : `os ${String(done)} cartões`} de hoje.`;
  return (
    <EmptyState
      tone="success"
      icon={CheckIcon}
      badge={StarIcon}
      title="Tudo em dia!"
      description={`${made} ${forecast(tomorrowCards(summary))}`}
      actions={
        <>
          <Link to="/practice" className={primary}>
            <PencilIcon aria-hidden="true" />
            Praticar com frases
          </Link>
          <Link to="/" className={secondary}>
            Voltar ao início
          </Link>
        </>
      }
    />
  );
}

/** Revisar sem nenhum cartão para mostrar (RF-024, FRD §7.1). */
export function ReviewEmptyState({ summary }: { summary: Summary }) {
  return (
    <div className="space-y-3.5 lg:space-y-4.5">
      <h1 className="font-heading flex min-h-11 items-center text-[1.625rem] leading-tight font-bold lg:min-h-0 lg:text-[1.75rem]">
        Revisar
      </h1>
      {content(summary)}
    </div>
  );
}
