import { useQuery } from "@tanstack/react-query";
import { useNavigate } from "@tanstack/react-router";
import { useEffect, useRef, useState, type SubmitEvent } from "react";

import { ErrorState } from "@/components/feedback/ErrorState";
import { Notice } from "@/components/feedback/Notice";
import { PageHeader } from "@/components/layout/PageHeader";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  LIMIT_TITLES,
  limitBlock,
  suggestionLimitDescription,
} from "@/features/ai-usage/limit-messages";
import { languageName } from "@/features/languages/languages";
import { languagesQueryOptions } from "@/features/languages/useLanguages";
import { extractApiError } from "@/features/terms/error-messages";
import { FooterBar } from "@/features/terms/FooterBar";
import { preventImeEnter } from "@/lib/ime";
import { useIsDesktop } from "@/lib/useIsDesktop";
import { cn } from "@/lib/utils";

import { Balloons } from "./Balloons";
import { useSaveSuggestion, useSuggestTerm } from "./queries";
import { SingleSuggestion, SuggestionOptions } from "./SuggestionResult";

const MAX_TEXT_LENGTH = 100;
const HAS_LETTER_OR_NUMBER = /[\p{L}\p{N}]/u;

const NOTICE_CLASS = "p-3.5 lg:[&>div]:text-base";

type View =
  "writing" | "searching" | "result" | "unrecognized" | "full_sentence" | "failure" | "limit";

/** "Escreva em português" (F-24): nada vai para cache nem para o armazenamento do navegador. */
export function PortugueseCaptureScreen() {
  const [text, setText] = useState("");
  const [selected, setSelected] = useState(0);
  // Texto sem letra nem número: a resposta é dada sem chamar a API.
  const [noWords, setNoWords] = useState(false);
  const search = useSuggestTerm();
  const save = useSaveSuggestion();
  const navigate = useNavigate();
  const languagesQuery = useQuery(languagesQueryOptions());
  const languages = languagesQuery.data;
  const isDesktop = useIsDesktop();
  const answerRef = useRef<HTMLDivElement>(null);

  const result = search.data;
  const block = limitBlock(extractApiError(search.error)?.code);
  const view: View = noWords
    ? "unrecognized"
    : search.isPending
      ? "searching"
      : block
        ? "limit"
        : search.isError
          ? "failure"
          : !result
            ? "writing"
            : result.outcome === "full_sentence"
              ? "full_sentence"
              : result.suggestions.length > 0
                ? "result"
                : "unrecognized";

  // O idioma ativo vale até a busca; depois, o da resposta (RN-007).
  const language = result?.language ?? search.variables?.body.language ?? languages?.active;
  const languageLabel = language ? languageName(language, languages).toLowerCase() : "";
  const suggestion = view === "result" ? result?.suggestions[selected] : undefined;
  const busy = search.isPending || save.isPending;
  const answered = view !== "writing" && view !== "searching";
  const showBalloons = view === "writing" || view === "searching";

  // Tira o foco do campo sem reabrir o teclado do celular.
  useEffect(() => {
    if (answered) answerRef.current?.focus();
  }, [answered]);

  function change(value: string) {
    setText(value);
    setSelected(0);
    setNoWords(false);
    search.reset();
    save.reset();
  }

  function handleSubmit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    const source = text.trim();
    if (!source || !languages || busy || view === "result" || view === "limit") return;
    if (!HAS_LETTER_OR_NUMBER.test(source)) {
      setNoWords(true);
      return;
    }
    setNoWords(false);
    setSelected(0);
    search.mutate({ body: { language: languages.active, text: source } });
  }

  function handleSave() {
    if (!suggestion || !result) return;
    save.mutate(
      {
        body: {
          language: result.language,
          term: suggestion.expression,
          source_text: search.variables.body.text,
          distinction: suggestion.distinction_pt,
        },
      },
      {
        // Só roda com a tela montada: quem saiu não é puxado de volta.
        onSuccess: () => {
          void navigate({ to: "/capture", replace: true });
        },
      },
    );
  }

  const buttonClass = isDesktop ? "min-w-55 max-w-full self-start" : "w-full";
  const existing = suggestion?.existing_term;
  let button;
  if (suggestion && existing) {
    button = (
      <Button
        key="view"
        type="button"
        size="lg"
        className={buttonClass}
        onClick={() => {
          void navigate({ to: "/terms/$termId", params: { termId: existing.id } });
        }}
      >
        Ver termo
      </Button>
    );
  } else if (suggestion) {
    button = (
      <Button
        key="save"
        type="button"
        size="lg"
        className={buttonClass}
        disabled={save.isPending}
        onClick={handleSave}
      >
        <span className="min-w-0 truncate">Salvar {suggestion.expression}</span>
      </Button>
    );
  } else {
    button = (
      <Button
        key="search"
        type="submit"
        size="lg"
        className={buttonClass}
        disabled={!text.trim() || !languages || search.isPending || view === "limit"}
      >
        {view === "searching"
          ? "Procurando…"
          : view === "failure"
            ? "Tentar de novo"
            : "Ver como se diz"}
      </Button>
    );
  }

  return (
    <section className="flex flex-col gap-4 lg:max-w-190">
      <PageHeader title="Escreva em português" backTo="/capture" desktopBack />
      {languagesQuery.isError && !languages ? (
        <ErrorState what="seus idiomas" onRetry={() => void languagesQuery.refetch()} inline />
      ) : (
        <form
          className="flex flex-col gap-4 lg:gap-4.5"
          onKeyDown={preventImeEnter}
          onSubmit={handleSubmit}
          noValidate
        >
          <div className="flex flex-col gap-1.5 lg:gap-2">
            <Label htmlFor="source-text" className="font-bold lg:text-[0.9375rem]">
              O que você quer dizer?
            </Label>
            <Input
              id="source-text"
              lang="pt-BR"
              autoFocus
              maxLength={MAX_TEXT_LENGTH}
              autoCapitalize="none"
              autoComplete="off"
              placeholder="Ex.: ficar de olho"
              className={cn(
                "border-primary rounded-[0.875rem] border-2 font-semibold",
                isDesktop
                  ? "h-14.5 text-[1.375rem] md:text-[1.375rem]"
                  : "h-13.5 text-xl md:text-xl",
              )}
              value={text}
              disabled={busy}
              onChange={(event) => {
                change(event.target.value);
              }}
            />
          </div>
          {isDesktop && !suggestion && button}

          {showBalloons ? (
            <div className="mt-14 flex flex-col gap-8.5 lg:mt-9.5">
              <Balloons text={text} searching={view === "searching"} />
              <p
                role="status"
                className="text-muted-foreground text-center font-semibold lg:text-[1.1875rem]"
              >
                {view === "searching"
                  ? `Procurando como se diz em ${languageLabel}…`
                  : text.trim() && languageLabel
                    ? `Descubra como se diz em ${languageLabel}`
                    : "Escreva uma palavra ou expressão curta"}
              </p>
            </div>
          ) : (
            <div
              ref={answerRef}
              tabIndex={-1}
              className="motion-safe:animate-result-enter outline-none"
            >
              {view === "result" &&
                result &&
                language &&
                (result.suggestions.length === 1 && suggestion ? (
                  <SingleSuggestion
                    suggestion={suggestion}
                    language={language}
                    languageLabel={languageLabel}
                  />
                ) : (
                  <SuggestionOptions
                    suggestions={result.suggestions}
                    language={language}
                    selected={selected}
                    onSelect={setSelected}
                    disabled={save.isPending}
                  />
                ))}
              {view === "unrecognized" && (
                <Notice
                  tone="neutral"
                  className={NOTICE_CLASS}
                  title="Não achei uma expressão para isso."
                  description="Confira se está escrito certo ou tente com outras palavras."
                />
              )}
              {view === "full_sentence" && (
                <Notice
                  tone="neutral"
                  className={NOTICE_CLASS}
                  title="Isso parece uma frase inteira."
                  description="Escreva só a palavra ou expressão que você quer aprender."
                />
              )}
              {view === "failure" && (
                <Notice
                  tone="danger"
                  className={NOTICE_CLASS}
                  role="status"
                  title="Não deu para procurar agora."
                  description="Seu texto continua aqui. Tente de novo."
                />
              )}
              {view === "limit" && block && (
                <Notice
                  tone="warning"
                  className={NOTICE_CLASS}
                  title={`${LIMIT_TITLES[block]}.`}
                  description={suggestionLimitDescription(block, languageLabel)}
                />
              )}
            </div>
          )}

          {isDesktop ? suggestion && button : <FooterBar>{button}</FooterBar>}
        </form>
      )}
    </section>
  );
}
