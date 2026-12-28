import { Link } from "@tanstack/react-router";
import { ChevronLeftIcon, HistoryIcon, RefreshCwIcon } from "lucide-react";
import { useEffect, useEffectEvent, useState } from "react";
import { toast } from "sonner";

import type { components } from "@/api/schema";
import { EmptyState } from "@/components/feedback/EmptyState";
import { ErrorState } from "@/components/feedback/ErrorState";
import { ListSkeleton } from "@/components/feedback/skeletons";
import { CardsIcon, PencilIcon } from "@/components/icons";
import { Button, buttonVariants } from "@/components/ui/button";
import { FooterBar } from "@/features/terms/FooterBar";
import { useIsDesktop } from "@/lib/useIsDesktop";

import { AttemptForm } from "./AttemptForm";
import { DrawnTerms } from "./DrawnTerms";
import { EvaluationView } from "./EvaluationView";
import { Recorder } from "./Recorder";
import { SentenceCard } from "./SentenceCard";
import { loadTermCount, saveTermCount, TERM_COUNTS, type TermCount } from "./term-count";
import { usePracticeDraw } from "./usePracticeDraw";
import { type SubmitFailure, submitFailure, useSubmitAttempt } from "./useSubmitAttempt";
import { useSuggestedAudioPolling } from "./useSuggestedAudioPolling";

type DrawnTerm = components["schemas"]["DrawnTermOut"];
type Attempt = components["schemas"]["AttemptOut"];
type Language = components["schemas"]["Language"];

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
  | {
      phase: "evaluated";
      roundId: string;
      terms: DrawnTerm[];
      attempt: Attempt;
      /** Voltou da avaliação para escrever outra tentativa na mesma rodada. */
      editing: boolean;
    };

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
    <div
      role="group"
      aria-label="Quantidade de termos"
      className="bg-muted flex rounded-xl p-[3px]"
    >
      {TERM_COUNTS.map((option) => (
        <Button
          key={option}
          type="button"
          variant="ghost"
          className="text-muted-foreground aria-pressed:bg-card aria-pressed:text-foreground aria-pressed:hover:bg-card h-9 w-11 rounded-[10px] px-0 text-[0.9375rem] aria-pressed:shadow-sm lg:h-9.5 lg:w-12"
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
function EvaluatedAttempt({
  roundId,
  attempt,
  language,
  onRecordingSaved,
}: {
  roundId: string;
  attempt: Attempt;
  language: Language;
  onRecordingSaved: (recording: NonNullable<Attempt["recording"]>, attemptId: string) => void;
}) {
  const suggested = useSuggestedAudioPolling(roundId, attempt);
  return (
    <EvaluationView
      columns
      evaluation={attempt.evaluation}
      suggestedAudio={suggested.audio}
      onAudioRefresh={suggested.refresh}
      sentence={<SentenceCard title="Sua frase" text={attempt.text} language={language} />}
      recordingSlot={
        <Recorder attemptId={attempt.id} recording={attempt.recording} onSaved={onRecordingSaved} />
      }
    />
  );
}

/** Tela "Praticar" (§5.1): sorteio, frase, avaliação; nada é salvo antes da 1ª avaliação. */
export function PracticeScreen({ language = "en" }: { language?: Language }) {
  const isDesktop = useIsDesktop();
  const [count, setCount] = useState<TermCount>(loadTermCount);
  const [state, setState] = useState<PracticeState>({ phase: "loading" });
  const [text, setText] = useState("");
  const [submitError, setSubmitError] =
    useState<Pick<SubmitFailure, "message" | "retryable" | "limit">>();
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
          setState({
            phase: "evaluated",
            roundId: data.round_id,
            terms,
            attempt: data.attempt,
            editing: false,
          });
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

  function setEditing(editing: boolean) {
    setState((current) => (current.phase === "evaluated" ? { ...current, editing } : current));
  }

  function handleRecordingSaved(recording: NonNullable<Attempt["recording"]>, attemptId: string) {
    setState((current) =>
      current.phase === "evaluated" && current.attempt.id === attemptId
        ? { ...current, attempt: { ...current.attempt, recording } }
        : current,
    );
  }

  const showingEvaluation = state.phase === "evaluated" && !state.editing;
  // Quem envia está no fim do formulário: a avaliação abre no começo.
  useEffect(() => {
    document.documentElement.scrollTop = 0;
  }, [showingEvaluation]);

  const busy = draw.isPending || swap.isPending || submit.isPending;

  if (state.phase === "evaluated" && !state.editing) {
    const redrawButton = (
      <Button
        type="button"
        size="lg"
        className="w-full lg:ml-auto lg:h-11.5 lg:w-auto lg:text-base"
        onClick={handleRedraw}
      >
        Praticar de novo
      </Button>
    );
    return (
      <section className="flex flex-col gap-4">
        <div className="flex min-h-11 items-center gap-1">
          <Button
            type="button"
            variant="ghost"
            size="icon"
            className="-ml-3"
            aria-label="Voltar"
            onClick={() => {
              setEditing(true);
            }}
          >
            <ChevronLeftIcon aria-hidden="true" className="size-6" />
          </Button>
          <h1 className="font-heading text-xl font-bold lg:text-[1.75rem]">Avaliação</h1>
          {isDesktop && redrawButton}
        </div>
        <EvaluatedAttempt
          key={state.attempt.id}
          roundId={state.roundId}
          attempt={state.attempt}
          language={language}
          onRecordingSaved={handleRecordingSaved}
        />
        {!isDesktop && <FooterBar>{redrawButton}</FooterBar>}
      </section>
    );
  }

  const historyLink = (
    <Link
      to="/practice/history"
      className={buttonVariants({
        variant: "ghost",
        className: "h-10 gap-1.5 px-2.5 lg:h-11 lg:gap-2 lg:px-3 lg:text-[0.9375rem]",
      })}
    >
      <HistoryIcon aria-hidden="true" className="text-muted-foreground size-4.5" />
      Histórico
    </Link>
  );

  if (state.phase === "empty") {
    return (
      <section className="flex flex-col gap-3.5">
        <div className="flex items-center justify-between gap-2">
          <h1 className="font-heading text-[1.625rem] font-bold lg:text-[1.75rem]">Praticar</h1>
          {historyLink}
        </div>
        <EmptyState
          icon={PencilIcon}
          badge={CardsIcon}
          title="Revise alguns cartões primeiro"
          description="A prática usa termos que você já começou a revisar. Depois da primeira revisão, eles aparecem aqui."
          actions={
            <Link to="/review" className={buttonVariants({ size: "lg" })}>
              <CardsIcon aria-hidden="true" />
              Ir para a revisão
            </Link>
          }
        />
      </section>
    );
  }

  const pickerRow = (
    <div className="flex items-center justify-between gap-2 lg:min-h-11">
      {isDesktop ? (
        <h2 className="text-[0.9375rem] font-bold">Seus termos</h2>
      ) : (
        <p className="text-muted-foreground text-sm">Use estes termos em até 2 frases</p>
      )}
      <TermCountPicker value={count} disabled={busy} onChange={handleCountChange} />
    </div>
  );

  let body;
  if (state.phase === "loading") {
    body = (
      <>
        {pickerRow}
        <ListSkeleton rows={count} />
      </>
    );
  } else if (state.phase === "load_error") {
    body = (
      <>
        {pickerRow}
        <ErrorState
          what="os termos"
          onRetry={() => {
            requestDraw(count);
          }}
        />
      </>
    );
  } else {
    const drawn = state.phase === "drawn";
    body = (
      <div className="flex flex-col gap-3 lg:flex-row lg:flex-wrap lg:items-start lg:gap-6">
        <div className="flex min-w-0 flex-col gap-3 lg:flex-[1_1_20rem] lg:gap-4">
          {pickerRow}
          {drawn && state.eligibleCount < count && (
            <p className="text-muted-foreground text-sm">{fewTermsMessage(state.eligibleCount)}</p>
          )}
          <DrawnTerms
            terms={state.terms}
            fixed={!drawn}
            swapDisabled={busy || !drawn || state.eligibleCount <= state.terms.length}
            unavailable={drawn ? state.unavailable : new Set()}
            onSwap={handleSwap}
            language={language}
          />
          <div className="flex flex-wrap items-center justify-between gap-2">
            <Button
              type="button"
              variant="ghost"
              className="text-primary hover:text-primary h-10 px-0 font-semibold hover:bg-transparent lg:h-11 lg:text-[0.9375rem]"
              disabled={busy}
              onClick={handleRedraw}
            >
              <RefreshCwIcon aria-hidden="true" className="size-4.5" />
              Sortear outros
            </Button>
            {!drawn && (
              <Button
                type="button"
                variant="link"
                className="px-0"
                disabled={busy}
                onClick={() => {
                  setSubmitError(undefined);
                  setEditing(false);
                }}
              >
                Ver avaliação
              </Button>
            )}
          </div>
        </div>
        <div className="min-w-0 lg:flex-[1.4_1_23.75rem]">
          <AttemptForm
            text={text}
            onTextChange={setText}
            onSubmit={handleSubmit}
            pending={submit.isPending}
            error={submitError?.message}
            retryable={submitError?.retryable ?? false}
            limit={submitError?.limit}
            language={language}
          />
        </div>
      </div>
    );
  }

  return (
    <section className="flex flex-col gap-3 lg:gap-4.5">
      <div className="flex items-center justify-between gap-2 lg:items-start">
        <div className="flex flex-col gap-1">
          <h1 className="font-heading text-[1.625rem] font-bold lg:text-[1.75rem]">Praticar</h1>
          {isDesktop && <p className="text-muted-foreground">Use estes termos em até 2 frases.</p>}
        </div>
        {historyLink}
      </div>
      {body}
    </section>
  );
}
