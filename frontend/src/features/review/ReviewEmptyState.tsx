import { Link } from "@tanstack/react-router";
import { CheckIcon, FlagIcon, InboxIcon, PauseIcon, PlusIcon } from "lucide-react";

import type { components } from "@/api/schema";
import { EmptyState } from "@/components/feedback/EmptyState";
import { buttonVariants } from "@/components/ui/button";

import { ContinueButton } from "./ContinueButton";
import { cards, tomorrowCards } from "./forecast";

type Summary = components["schemas"]["SessionSummarySchema"];

const primary = buttonVariants({ size: "lg" });
const secondary = buttonVariants({ variant: "outline", size: "lg" });

function content(summary: Summary) {
  if (!summary.has_any_card) {
    return (
      <EmptyState
        icon={InboxIcon}
        badge={PlusIcon}
        title="Nenhum cartão para revisar ainda"
        description="Cada termo que você adiciona vira um cartão assim que a IA termina de prepará-lo."
        actions={
          <>
            <Link to="/capture" className={primary}>
              Adicionar termo
            </Link>
            <Link to="/import" className={secondary}>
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
        icon={FlagIcon}
        badge={PauseIcon}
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
      icon={CheckIcon}
      badge={CheckIcon}
      title="Tudo em dia!"
      description={`${made} Amanhã: cerca de ${cards(tomorrowCards(summary))}.`}
      actions={
        <>
          <Link to="/practice" className={primary}>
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
    <div className="space-y-4">
      <h1 className="font-heading text-2xl font-bold">Revisar</h1>
      {content(summary)}
    </div>
  );
}
