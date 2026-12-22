import { useQuery } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { ChevronLeftIcon, SearchIcon, XIcon } from "lucide-react";
import { useRef, useState, type ReactNode } from "react";
import { toast } from "sonner";

import { $api, ApiError } from "@/api/client";
import type { components } from "@/api/schema";
import { BalloonArt } from "@/components/feedback/BalloonArt";
import { ErrorState } from "@/components/feedback/ErrorState";
import { DetailSkeleton } from "@/components/feedback/skeletons";
import { StatePanel } from "@/components/feedback/StatePanel";
import { PencilIcon, QuestionIcon } from "@/components/icons";
import { Button, buttonVariants } from "@/components/ui/button";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { AudioButton } from "@/features/audio/AudioButton";
import { RetryAudioButton } from "@/features/audio/RetryAudioButton";
import { EnrichmentEditForm } from "@/features/enrichment/EnrichmentEditForm";
import { EnrichmentNotices } from "@/features/enrichment/EnrichmentNotices";
import { EnrichmentFacts, EnrichmentHeadline } from "@/features/enrichment/EnrichmentSummary";
import { EnrichmentView } from "@/features/enrichment/EnrichmentView";
import { MergeBanner } from "@/features/enrichment/MergeBanner";
import { AUDIO_POLL_MAX_MS, isProcessing, POLL_INTERVAL_MS } from "@/features/enrichment/polling";
import { ProcessingNotice } from "@/features/enrichment/ProcessingNotice";
import { SentenceList } from "@/features/enrichment/SentenceList";
import { languageName } from "@/features/languages/languages";
import { languagesQueryOptions } from "@/features/languages/useLanguages";
import { ReviewBlock } from "@/features/review/ReviewBlock";
import { useIsDesktop } from "@/lib/useIsDesktop";
import { cn } from "@/lib/utils";

import { ConfirmDialog } from "./ConfirmDialog";
import { extractApiError, GENERIC_ERROR_MESSAGE, messageFor } from "./error-messages";
import { MarkedTerm } from "./MarkedTerm";
import { OccurrenceItem } from "./OccurrenceItem";
import { TermActionsMenu } from "./TermActionsMenu";
import { TermEditForm } from "./TermEditForm";
import { TermPracticeSection } from "./TermPracticeSection";
import { TermPreparing } from "./TermPreparing";
import { useDeleteTerm, useRefreshTerm } from "./useTermMutations";

type Detail = components["schemas"]["TermDetailResponse"];

const TAB =
  "text-muted-foreground data-active:text-primary data-active:border-b-primary flex-none rounded-none border-0 border-b-[3px] border-b-transparent px-0.5 text-sm font-semibold after:hidden data-active:bg-transparent data-active:font-bold data-active:shadow-none lg:text-base";

/** Identifica os áudios "gerando"; `null` sem nenhum. */
function generatingSignature(term: Detail): string | null {
  const generating = [
    term.audio,
    ...term.sentences.map((sentence) => sentence.audio),
    ...term.occurrences.map((occurrence) => occurrence.context_audio),
  ].filter((audio) => audio?.status === "generating");
  if (generating.length === 0) return null;
  return generating.map((audio) => audio?.clip_id ?? "new").join(",");
}

/** A frase única já está em "Onde você viu"; no não reconhecido, o vazio não informa nada. */
function redundantOrigin(term: Detail, preparing: boolean, unrecognized: boolean): boolean {
  if (term.notes) return false;
  if (unrecognized) return term.occurrences.length === 0;
  const [only, ...others] = term.occurrences;
  return (
    preparing &&
    others.length === 0 &&
    (only === undefined || (only.context_sentence !== null && only.source_url === null))
  );
}

export function TermDetail({ termId }: { termId: string }) {
  const audioPoll = useRef<{ signature: string; since: number } | null>(null);
  const query = $api.useQuery(
    "get",
    "/api/v1/terms/{term_id}",
    { params: { path: { term_id: termId } } },
    {
      // Enquanto o termo está na fila, sempre; áudio "gerando", até AUDIO_POLL_MAX_MS sem mudança.
      refetchInterval: (current) => {
        const data = current.state.data;
        if (!data) return false;
        if (isProcessing(data.status)) return POLL_INTERVAL_MS;
        const signature = generatingSignature(data);
        if (signature === null) {
          audioPoll.current = null;
          return false;
        }
        const now = Date.now();
        if (audioPoll.current?.signature !== signature) {
          audioPoll.current = { signature, since: now };
        }
        return now - audioPoll.current.since < AUDIO_POLL_MAX_MS ? POLL_INTERVAL_MS : false;
      },
    },
  );
  const [editing, setEditing] = useState(false);
  const [confirming, setConfirming] = useState(false);
  const remove = useDeleteTerm(termId);

  if (query.isPending) {
    return <DetailSkeleton />;
  }
  if (query.isError) {
    if (query.error instanceof ApiError && query.error.status === 404) {
      return (
        <StatePanel
          art={<BalloonArt icon={SearchIcon} badge={XIcon} tone="muted" />}
          title="Termo não encontrado."
          actions={
            <Link to="/terms" className={buttonVariants({ variant: "outline", size: "lg" })}>
              Voltar para a lista
            </Link>
          }
        />
      );
    }
    return (
      <ErrorState
        what="o termo"
        onRetry={() => {
          void query.refetch();
        }}
      />
    );
  }

  const term = query.data;
  const preparing = term.enrichment === null && isProcessing(term.status);
  const unrecognized = term.enrichment === null && term.status === "unrecognized";

  function handleDelete() {
    remove.mutate(
      { params: { path: { term_id: termId } } },
      {
        onError: (error) => {
          setConfirming(false);
          const apiError = extractApiError(error);
          toast.error(apiError ? messageFor(apiError) : GENERIC_ERROR_MESSAGE);
        },
      },
    );
  }

  const menu = (
    <TermActionsMenu
      term={term}
      onEdit={() => {
        setEditing(true);
      }}
      onDelete={() => {
        setConfirming(true);
      }}
    />
  );

  return (
    <div className="flex flex-col gap-3.5 lg:gap-4.5">
      <TermHeader
        term={term}
        compact={preparing || unrecognized}
        menu={menu}
        form={
          editing ? (
            <TermEditForm
              term={term}
              onDone={() => {
                setEditing(false);
              }}
            />
          ) : null
        }
      />

      {unrecognized && (
        <Unrecognized
          term={term}
          editing={editing}
          onEdit={() => {
            setEditing(true);
          }}
          onDelete={() => {
            setConfirming(true);
          }}
        />
      )}
      {term.review && <ReviewBlock review={term.review} />}
      {term.merge_proposal && <MergeBanner term={term} proposal={term.merge_proposal} />}
      <EnrichmentNotices term={term} />
      {preparing && <TermPreparing term={term} />}
      {!preparing && isProcessing(term.status) && <ProcessingNotice />}
      {term.enrichment ? (
        <TermTabs term={term} enrichment={term.enrichment} />
      ) : (
        <>
          {!redundantOrigin(term, preparing, unrecognized) && <TermOrigin term={term} />}
          <TermPracticeSection rounds={term.practice_rounds} />
        </>
      )}

      <ConfirmDialog
        sheet
        open={confirming}
        onOpenChange={setConfirming}
        title="Excluir este termo?"
        description="As frases, os áudios e o progresso dele serão apagados e não dá para desfazer. Sua ofensiva não muda."
        pending={remove.isPending}
        onConfirm={handleDelete}
      />
    </div>
  );
}

interface TermHeaderProps {
  term: Detail;
  /** Em preparo ou não reconhecido: título menor, na linha do voltar. */
  compact: boolean;
  menu: ReactNode;
  /** Formulário de edição, no lugar do título. */
  form: ReactNode;
}

function TermHeader({ term, compact, menu, form }: TermHeaderProps) {
  const isDesktop = useIsDesktop();
  const refresh = useRefreshTerm(term.id);
  // Ao lado do título só cabe a seta; acima dele, no desktop, vai com o nome da lista.
  const named = isDesktop && !(compact && !form);
  const back = (
    <Link
      to="/terms"
      aria-label={named ? undefined : "Voltar para Termos"}
      className={cn(
        "flex h-11 shrink-0 items-center",
        named
          ? "text-primary gap-1 text-[0.9375rem] font-semibold"
          : "-ml-2 w-11 justify-center lg:-ml-3",
      )}
    >
      <ChevronLeftIcon aria-hidden="true" className={named ? "size-5" : "size-6"} />
      {named && "Termos"}
    </Link>
  );

  if (compact && !form) {
    return (
      <div className="flex items-center gap-1">
        {back}
        <h1 className="font-heading min-w-0 flex-1 text-[1.375rem] font-bold break-words lg:text-[1.75rem]">
          {term.text}
        </h1>
        {menu}
      </div>
    );
  }

  const payload = term.enrichment?.payload;
  return (
    <div className="flex flex-col gap-1 lg:gap-1.5">
      <div className="-mr-2 flex items-center justify-between">
        {back}
        {menu}
      </div>
      {form ?? (
        <div className="flex flex-col gap-3.5 lg:flex-row lg:flex-wrap lg:items-end lg:justify-between lg:gap-5">
          <div className="flex min-w-0 flex-col gap-1 lg:gap-1.5">
            <div className="flex items-center gap-2.5 lg:gap-3.5">
              <h1 className="font-heading min-w-0 text-[2.125rem] leading-tight font-bold break-words lg:text-[2.875rem]">
                {term.text}
              </h1>
              <AudioButton
                audio={term.audio}
                label={term.text}
                variant="term"
                className="relative size-10 after:absolute after:-inset-0.5 lg:size-11"
              />
              <RetryAudioButton audio={term.audio} onRefresh={refresh} />
            </div>
            {payload && <EnrichmentHeadline payload={payload} language={term.language} />}
          </div>
          {payload && <EnrichmentFacts payload={payload} />}
        </div>
      )}
    </div>
  );
}

function Unrecognized({
  term,
  editing,
  onEdit,
  onDelete,
}: {
  term: Detail;
  editing: boolean;
  onEdit: () => void;
  onDelete: () => void;
}) {
  const { data: languages } = useQuery(languagesQueryOptions());
  if (editing) return null;
  return (
    <StatePanel
      art={<BalloonArt icon={SearchIcon} badge={QuestionIcon} tone="muted" />}
      title={`Não reconhecemos “${term.text}” em ${languageName(term.language, languages).toLowerCase()}`}
      description="Se foi erro de digitação, corrija o texto. Se for de outro idioma, troque o idioma ativo e adicione de novo."
      actions={
        <>
          <Button size="lg" onClick={onEdit}>
            <PencilIcon aria-hidden="true" />
            Corrigir o texto
          </Button>
          <Button size="lg" variant="outline" onClick={onDelete}>
            Excluir termo
          </Button>
        </>
      }
    />
  );
}

function TermTabs({
  term,
  enrichment,
}: {
  term: Detail;
  enrichment: NonNullable<Detail["enrichment"]>;
}) {
  const [editing, setEditing] = useState(false);
  const refresh = useRefreshTerm(term.id);
  const example =
    term.sentences.find((sentence) => sentence.origin === "ai_generated") ?? term.sentences[0];
  const tabs = [
    { value: "senses", label: "Sentidos" },
    { value: "sentences", label: `Frases · ${String(term.sentences.length)}` },
    { value: "practice", label: `Prática · ${String(term.practice_rounds.length)}` },
    { value: "origin", label: `Origem · ${String(term.occurrences.length)}` },
  ];

  return (
    <Tabs defaultValue="senses" className="gap-3.5 lg:gap-4.5">
      <TabsList
        variant="line"
        className="w-full justify-start gap-4.5 overflow-x-auto overflow-y-hidden border-b p-0 lg:gap-7"
      >
        {tabs.map((tab) => (
          <TabsTrigger key={tab.value} value={tab.value} className={TAB}>
            {tab.label}
          </TabsTrigger>
        ))}
      </TabsList>

      <TabsContent value="senses" keepMounted className="text-base">
        {editing ? (
          <EnrichmentEditForm
            termId={term.id}
            payload={enrichment.payload}
            language={term.language}
            onDone={() => {
              setEditing(false);
            }}
          />
        ) : (
          <EnrichmentView
            payload={enrichment.payload}
            language={term.language}
            example={
              example && (
                <div className="mt-1.5 flex items-start gap-2 border-t pt-2.5">
                  <p className="flex-1 text-[0.9375rem] leading-normal break-words italic">
                    <MarkedTerm
                      text={example.text}
                      forms={[
                        term.text,
                        enrichment.canonical_form,
                        ...(enrichment.payload.inflections ?? []),
                      ]}
                    />
                  </p>
                  <AudioButton audio={example.audio} label={example.text} variant="sentence" />
                  <RetryAudioButton audio={example.audio} onRefresh={refresh} />
                </div>
              )
            }
            footer={
              <Button
                variant="link"
                className="h-11 px-0 font-semibold underline underline-offset-2"
                onClick={() => {
                  setEditing(true);
                }}
              >
                Editar enriquecimento
              </Button>
            }
          />
        )}
      </TabsContent>

      <TabsContent value="sentences" keepMounted className="text-base">
        <SentenceList termId={term.id} sentences={term.sentences} />
      </TabsContent>

      <TabsContent value="practice" keepMounted className="text-base">
        {term.practice_rounds.length === 0 ? (
          <p className="text-muted-foreground">Você ainda não usou este termo na prática.</p>
        ) : (
          <TermPracticeSection rounds={term.practice_rounds} />
        )}
      </TabsContent>

      <TabsContent value="origin" keepMounted className="text-base">
        <TermOrigin term={term} />
      </TabsContent>
    </Tabs>
  );
}

/** Onde o termo foi visto: notas e ocorrências, com a frase de contexto e o áudio dela. */
function TermOrigin({ term }: { term: Detail }) {
  const senses = term.enrichment?.payload.senses ?? [];
  return (
    <section className="flex flex-col gap-3">
      <h2 className="sr-only">Ocorrências</h2>
      {term.notes && (
        <div className="bg-card flex flex-col gap-1 rounded-xl border p-4">
          <h3 className="text-muted-foreground text-xs font-bold tracking-[0.05em] uppercase">
            Notas
          </h3>
          <p className="break-words whitespace-pre-wrap">{term.notes}</p>
        </div>
      )}
      {term.occurrences.length === 0 ? (
        <p className="text-muted-foreground">Nenhuma ocorrência.</p>
      ) : (
        <ul className="flex flex-col gap-3">
          {term.occurrences.map((occurrence) => (
            <li key={occurrence.id} className="bg-card rounded-xl border p-4">
              <OccurrenceItem
                termId={term.id}
                occurrence={occurrence}
                sense={occurrence.sense_index == null ? undefined : senses[occurrence.sense_index]}
              />
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
