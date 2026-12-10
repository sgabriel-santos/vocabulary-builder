import { Link } from "@tanstack/react-router";
import { useEffect, useEffectEvent, useState } from "react";
import { toast } from "sonner";

import type { components } from "@/api/schema";
import { Button, buttonVariants } from "@/components/ui/button";

import { AttemptForm } from "./AttemptForm";
import { DrawnTerms } from "./DrawnTerms";
import { EvaluationView } from "./EvaluationView";
import { Recorder } from "./Recorder";
import { loadTermCount, saveTermCount, TERM_COUNTS, type TermCount } from "./term-count";
import { usePracticeDraw } from "./usePracticeDraw";
import { type SubmitFailure, submitFailure, useSubmitAttempt } from "./useSubmitAttempt";
import { useSuggestedAudioPolling } from "./useSuggestedAudioPolling";

type DrawnTerm = components["schemas"]["DrawnTermOut"];
type Attempt = components["schemas"]["AttemptOut"];

// "Avaliando" não é uma fase: é o envio pendente sobre a fase anterior, que volta intacta em erro.
type PracticeState =
  | { phase: "loading" }
  | { phase: "load_error" }
  | { phase: "empty" }
  | {
      phase: "drawn";
      terms: DrawnTerm[];
      eligibleCount: number;
      unavailable: ReadonlySet<string>;
    }
  | { phase: "evaluated"; roundId: string; terms: DrawnTerm[]; attempt: Attempt };

export const NO_ELIGIBLE_MESSAGE =
  "Revise alguns cartões primeiro: só entram na prática termos que você já começou a revisar";
const SWAP_FAILED_MESSAGE = "Não foi possível trocar o termo. Tente de novo.";

function fewTermsMessage(count: number): string {
  return count === 1
    ? "Só há 1 termo disponível para a prática"
    : `Só há ${String(count)} termos disponíveis para a prática`;
}

function TermCountPicker({
  value,
  disabled,
  onChange,
}: {
  value: TermCount;
  disabled: boolean;
  onChange: (count: TermCount) => void;
}) {
  return (
    <div role="group" aria-labelledby="term-count-label" className="flex items-center gap-2">
      <span id="term-count-label" className="text-sm">
        Termos:
      </span>
      {TERM_COUNTS.map((option) => (
        <Button
          key={option}
          type="button"
          size="sm"
          variant={option === value ? "default" : "outline"}
          aria-pressed={option === value}
          disabled={disabled}
          onClick={() => {
            if (option !== value) onChange(option);
          }}
        >
          {option}
        </Button>
      ))}
    </div>
  );
}

/** Tentativa exibida; uma instância por tentativa (`key`), por causa da espera pelo áudio. */
function EvaluatedAttempt({ roundId, attempt }: { roundId: string; attempt: Attempt }) {
  const suggested = useSuggestedAudioPolling(roundId, attempt);
  return (
    <section aria-label="Avaliação" className="border-t pt-4">
      <EvaluationView
        evaluation={attempt.evaluation}
        suggestedAudio={suggested.audio}
        onAudioRefresh={suggested.refresh}
        recordingSlot={<Recorder attemptId={attempt.id} recording={attempt.recording} />}
      />
    </section>
  );
}

/** Tela "Praticar" (§5.1): sorteio, frase, avaliação; nada é salvo antes da 1ª avaliação. */
export function PracticeScreen() {
  const [count, setCount] = useState<TermCount>(loadTermCount);
  const [state, setState] = useState<PracticeState>({ phase: "loading" });
  const [text, setText] = useState("");
  const [submitError, setSubmitError] = useState<Pick<SubmitFailure, "message" | "retryable">>();
  const draw = usePracticeDraw();
  const swap = usePracticeDraw();
  const submit = useSubmitAttempt();

  function startDraw(termCount: TermCount) {
    // Callbacks do `mutate` só valem para a última chamada: um sorteio antigo não sobrescreve.
    draw.mutate(
      { body: { count: termCount, exclude_term_ids: [] } },
      {
        onSuccess: (data) => {
          setState(
            data.terms.length === 0
              ? { phase: "empty" }
              : {
                  phase: "drawn",
                  terms: data.terms,
                  eligibleCount: data.eligible_count,
                  unavailable: new Set(),
                },
          );
        },
        onError: () => {
          setState({ phase: "load_error" });
        },
      },
    );
  }

  function requestDraw(termCount: TermCount) {
    setState({ phase: "loading" });
    setSubmitError(undefined);
    startDraw(termCount);
  }

  // O estado inicial já é "loading": no mount só falta pedir o sorteio.
  const drawOnMount = useEffectEvent(() => {
    startDraw(count);
  });
  useEffect(() => {
    drawOnMount();
  }, []);

  function handleCountChange(next: TermCount) {
    setCount(next);
    saveTermCount(next);
    // Depois do envio os termos ficam fixos: a escolha vale para o próximo sorteio.
    if (state.phase !== "evaluated") requestDraw(next);
  }

  function handleRedraw() {
    setText("");
    requestDraw(count);
  }

  function handleSwap(termId: string) {
    if (state.phase !== "drawn") return;
    swap.mutate(
      { body: { count: 1, exclude_term_ids: state.terms.map((term) => term.id) } },
      {
        onSuccess: (data) => {
          setState((current) => {
            if (current.phase !== "drawn") return current;
            const [replacement] = data.terms;
            if (replacement === undefined)
              return { ...current, eligibleCount: data.eligible_count };
            const unavailable = new Set(current.unavailable);
            unavailable.delete(termId);
            return {
              ...current,
              terms: current.terms.map((term) => (term.id === termId ? replacement : term)),
              eligibleCount: data.eligible_count,
              unavailable,
            };
          });
        },
        onError: () => {
          toast.error(SWAP_FAILED_MESSAGE);
        },
      },
    );
  }

  function handleSubmit() {
    if (state.phase !== "drawn" && state.phase !== "evaluated") return;
    const terms = state.terms;
    const body =
      state.phase === "evaluated"
        ? { round_id: state.roundId, text }
        : { term_ids: terms.map((term) => term.id), text };
    setSubmitError(undefined);
    submit.mutate(
      { body },
      {
        onSuccess: (data) => {
          setState({ phase: "evaluated", roundId: data.round_id, terms, attempt: data.attempt });
        },
        onError: (error) => {
          const failure = submitFailure(error);
          setSubmitError(failure);
          if (failure.unavailableTermIds.length > 0) {
            setState((current) =>
              current.phase === "drawn"
                ? { ...current, unavailable: new Set(failure.unavailableTermIds) }
                : current,
            );
          }
        },
      },
    );
  }

  const busy = draw.isPending || swap.isPending || submit.isPending;

  let body;
  if (state.phase === "loading") {
    body = <p className="text-muted-foreground">Sorteando termos…</p>;
  } else if (state.phase === "load_error") {
    body = (
      <div role="alert" className="space-y-2">
        <p className="text-destructive">Não foi possível sortear os termos.</p>
        <Button
          variant="outline"
          size="sm"
          onClick={() => {
            requestDraw(count);
          }}
        >
          Tentar novamente
        </Button>
      </div>
    );
  } else if (state.phase === "empty") {
    body = (
      <div className="space-y-3">
        <p>{NO_ELIGIBLE_MESSAGE}</p>
        <Link to="/review" className={buttonVariants({ variant: "outline" })}>
          Ir para a revisão
        </Link>
      </div>
    );
  } else {
    const drawn = state.phase === "drawn";
    body = (
      <div className="space-y-4">
        {drawn && state.eligibleCount < count && (
          <p className="text-muted-foreground text-sm">{fewTermsMessage(state.eligibleCount)}</p>
        )}
        <DrawnTerms
          terms={state.terms}
          fixed={!drawn}
          swapDisabled={busy || !drawn || state.eligibleCount <= state.terms.length}
          unavailable={drawn ? state.unavailable : new Set()}
          onSwap={handleSwap}
        />
        <Button type="button" variant="outline" disabled={busy} onClick={handleRedraw}>
          Sortear de novo
        </Button>
        <AttemptForm
          text={text}
          onTextChange={setText}
          onSubmit={handleSubmit}
          pending={submit.isPending}
          error={submitError?.message}
          retryable={submitError?.retryable ?? false}
        />
        {state.phase === "evaluated" && (
          <EvaluatedAttempt
            key={state.attempt.id}
            roundId={state.roundId}
            attempt={state.attempt}
          />
        )}
      </div>
    );
  }

  return (
    <section className="space-y-4">
      <div className="flex flex-wrap items-center gap-2">
        <h1 className="mr-auto text-2xl font-semibold">Praticar</h1>
        <Link to="/practice/history" className={buttonVariants({ variant: "ghost", size: "sm" })}>
          Histórico
        </Link>
      </div>
      {state.phase !== "empty" && (
        <TermCountPicker value={count} disabled={busy} onChange={handleCountChange} />
      )}
      {body}
    </section>
  );
}
