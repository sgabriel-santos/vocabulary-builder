import { useState } from "react";
import { toast } from "sonner";

import type { components } from "@/api/schema";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { RetryAudioButton } from "@/features/audio/RetryAudioButton";
import { SentenceAudio } from "@/features/audio/SentenceAudio";
import { ConfirmDialog } from "@/features/terms/ConfirmDialog";
import { errorMessage } from "@/features/terms/error-messages";
import { useRefreshTerm } from "@/features/terms/useTermMutations";

import { Reveal } from "./Reveal";
import { SentenceForm } from "./SentenceForm";
import { useAddSentence, useDeleteSentence, useEditSentence } from "./useEnrichmentMutations";

type Sentence = components["schemas"]["SentenceResponse"];
type Occurrence = components["schemas"]["OccurrenceResponse"];

function SentenceItem({ termId, sentence }: { termId: string; sentence: Sentence }) {
  const [editing, setEditing] = useState(false);
  const [confirming, setConfirming] = useState(false);
  const edit = useEditSentence(termId);
  const remove = useDeleteSentence(termId);
  const refresh = useRefreshTerm(termId);
  const path = { term_id: termId, sentence_id: sentence.id };
  const own = sentence.origin === "user_written";

  if (editing) {
    return (
      <SentenceForm
        idPrefix={`sentence-${sentence.id}`}
        initial={sentence}
        pending={edit.isPending}
        serverError={edit.isError ? errorMessage(edit.error) : undefined}
        onSubmit={(body) => {
          edit.mutate(
            { params: { path }, body },
            {
              onSuccess: () => {
                setEditing(false);
                toast.success("Frase atualizada.");
              },
            },
          );
        }}
        onCancel={() => {
          edit.reset();
          setEditing(false);
        }}
      />
    );
  }

  function handleDelete() {
    remove.mutate(
      { params: { path } },
      {
        onSuccess: () => {
          setConfirming(false);
          toast.success("Frase excluída.");
        },
        onError: (error) => {
          setConfirming(false);
          toast.error(errorMessage(error));
        },
      },
    );
  }

  return (
    <div className="space-y-1">
      <p className="break-words">
        {sentence.text}
        {own && (
          <Badge variant="outline" className="ml-2 align-middle">
            sua frase
          </Badge>
        )}
      </p>
      {sentence.translation_pt && <Reveal>{sentence.translation_pt}</Reveal>}
      <div className="-ml-2 flex flex-wrap items-center gap-1">
        <SentenceAudio audio={sentence.audio} label={sentence.text} />
        <RetryAudioButton audio={sentence.audio} onRefresh={refresh} />
        {own && (
          <Button
            size="xs"
            variant="ghost"
            aria-label={`Editar frase: ${sentence.text}`}
            onClick={() => {
              setEditing(true);
            }}
          >
            Editar
          </Button>
        )}
        <Button
          size="xs"
          variant="ghost"
          aria-label={`Excluir frase: ${sentence.text}`}
          onClick={() => {
            setConfirming(true);
          }}
        >
          Excluir
        </Button>
      </div>
      <ConfirmDialog
        open={confirming}
        onOpenChange={setConfirming}
        title="Excluir esta frase?"
        description={sentence.text}
        pending={remove.isPending}
        onConfirm={handleDelete}
      />
    </div>
  );
}

function AddSentence({ termId }: { termId: string }) {
  const [adding, setAdding] = useState(false);
  const add = useAddSentence(termId);

  if (!adding) {
    return (
      <Button
        variant="outline"
        size="sm"
        onClick={() => {
          setAdding(true);
        }}
      >
        Adicionar frase
      </Button>
    );
  }
  return (
    <SentenceForm
      idPrefix="new-sentence"
      pending={add.isPending}
      serverError={add.isError ? errorMessage(add.error) : undefined}
      onSubmit={(body) => {
        add.mutate(
          { params: { path: { term_id: termId } }, body },
          {
            onSuccess: () => {
              add.reset();
              setAdding(false);
              toast.success("Frase adicionada.");
            },
          },
        );
      }}
      onCancel={() => {
        add.reset();
        setAdding(false);
      }}
    />
  );
}

interface SentenceListProps {
  termId: string;
  sentences: Sentence[];
  occurrences: Occurrence[];
}

/** Frases da IA, próprias e de contexto juntas (RF-008); as de contexto continuam na ocorrência. */
export function SentenceList({ termId, sentences, occurrences }: SentenceListProps) {
  const contexts = occurrences.filter((occurrence) => occurrence.context_sentence);
  const refresh = useRefreshTerm(termId);

  return (
    <section className="space-y-3">
      <h2 className="text-lg font-semibold">Frases</h2>
      {(sentences.length > 0 || contexts.length > 0) && (
        <ul className="space-y-3">
          {sentences.map((sentence) => (
            <li key={sentence.id}>
              <SentenceItem termId={termId} sentence={sentence} />
            </li>
          ))}
          {contexts.map((occurrence) => (
            <li key={occurrence.id} className="space-y-1">
              <p className="break-words">
                {occurrence.context_sentence}
                <Badge variant="outline" className="ml-2 align-middle">
                  sua frase de contexto
                </Badge>
              </p>
              {occurrence.context_audio && (
                <div className="-ml-2 flex flex-wrap items-center gap-1">
                  <SentenceAudio
                    audio={occurrence.context_audio}
                    label={occurrence.context_sentence ?? ""}
                  />
                  <RetryAudioButton audio={occurrence.context_audio} onRefresh={refresh} />
                </div>
              )}
            </li>
          ))}
        </ul>
      )}
      <AddSentence termId={termId} />
    </section>
  );
}
