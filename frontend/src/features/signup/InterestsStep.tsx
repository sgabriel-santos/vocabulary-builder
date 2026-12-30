import { useQueryClient } from "@tanstack/react-query";
import { useState, type SubmitEvent } from "react";

import { $api } from "@/api/client";
import { Notice } from "@/components/feedback/Notice";
import { Button } from "@/components/ui/button";
import { AuthTitle } from "@/features/auth/AuthTitle";
import { InterestPicker } from "@/features/interests/InterestPicker";

import { LearnMore } from "./LearnMore";
import { useStartAtTop } from "./step-transition";

/** Passo 3 do cadastro, opcional (RF-004). */
export function InterestsStep({ onDone }: { onDone: () => void }) {
  useStartAtTop();
  const [editedTopics, setTopics] = useState<string[]>();
  const [editedText, setText] = useState<string>();
  const queryClient = useQueryClient();
  // Gravar substitui tudo: uma conta que já tem interesses parte deles.
  const { data: stored } = $api.useQuery("get", "/api/v1/settings");
  const topics = editedTopics ?? stored?.interest_topics ?? [];
  const text = editedText ?? stored?.interests ?? "";
  const languages = $api.useQuery("get", "/api/v1/languages");
  const save = $api.useMutation("put", "/api/v1/settings/interests", {
    onSuccess: async () => {
      await queryClient.invalidateQueries({
        queryKey: $api.queryOptions("get", "/api/v1/settings").queryKey,
      });
      onDone();
    },
  });

  function handleSubmit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    const free = text.trim();
    const hadInterests = Boolean(stored?.interests) || Boolean(stored?.interest_topics.length);
    if (topics.length === 0 && free === "" && !hadInterests) onDone();
    else save.mutate({ body: { topics, text: free === "" ? null : text } });
  }

  return (
    <form className="flex flex-col gap-4.5" onSubmit={handleSubmit}>
      <AuthTitle step={3}>Do que você gosta?</AuthTitle>
      <div className="text-muted-foreground -mt-1.5 text-base">
        Escolha temas para as suas frases de exemplo.{" "}
        {languages.data && <LearnMore topic="interests" language={languages.data.active} />}
      </div>
      <InterestPicker
        topics={topics}
        onTopicsChange={setTopics}
        text={text}
        onTextChange={setText}
        textClassName="bg-background"
      />
      {save.isError && (
        <Notice
          tone="danger"
          title="Não foi possível salvar os interesses"
          description="Tente de novo."
        />
      )}
      <div className="flex flex-col gap-2">
        <Button type="submit" size="lg" className="w-full" disabled={save.isPending}>
          Continuar
        </Button>
        <Button
          type="button"
          variant="ghost"
          className="text-primary hover:text-primary font-heading h-12 w-full text-base font-bold"
          disabled={save.isPending}
          onClick={onDone}
        >
          Pular
        </Button>
      </div>
    </form>
  );
}
