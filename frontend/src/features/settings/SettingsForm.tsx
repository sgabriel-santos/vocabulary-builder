import { useQueryClient } from "@tanstack/react-query";
import { useState, type SubmitEvent } from "react";
import { toast } from "sonner";

import { $api } from "@/api/client";
import type { components } from "@/api/schema";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Textarea } from "@/components/ui/textarea";
import { formatUsd, formatUsdPrecise } from "@/features/enrichment/format";
import { errorMessage, extractApiError, messageFor } from "@/features/terms/error-messages";
import { preventImeEnter } from "@/lib/ime";
import { FormField } from "@/features/terms/FormField";
import { SESSION_KEY } from "@/features/review/session-query";
import { LIST_KEY } from "@/features/terms/useTermMutations";

import { costLimitInput, parseCostLimit } from "./cost-limit";
import {
  parseReviewInputs,
  REVIEW_FIELDS,
  type ReviewField,
  reviewInputs,
  type ReviewInputs,
} from "./review-settings";

type Settings = components["schemas"]["SettingsResponse"];
type CefrLevel = components["schemas"]["CefrLevel"];

const CEFR_LEVELS: readonly CefrLevel[] = ["A1", "A2", "B1", "B2", "C1", "C2"];
const CEFR_OPTIONS = CEFR_LEVELS.map((level) => ({ value: level, label: level }));
const INTERESTS_MAX = 500;
const SETTINGS_KEY = ["get", "/api/v1/settings"] as const;

function SpendingSummary({ settings }: { settings: Settings }) {
  return (
    <dl className="grid gap-1 text-sm sm:grid-cols-[auto_1fr] sm:gap-x-4">
      <dt className="text-muted-foreground">Gasto hoje</dt>
      <dd>
        {formatUsdPrecise(settings.spent_today_usd)} de {formatUsd(settings.daily_cost_limit_usd)}
      </dd>
      <dt className="text-muted-foreground">Custo médio por termo</dt>
      <dd>
        {settings.avg_cost_per_term_usd === null
          ? "—"
          : formatUsdPrecise(settings.avg_cost_per_term_usd)}
      </dd>
    </dl>
  );
}

interface AutoplaySwitchProps {
  id: string;
  label: string;
  checked: boolean;
  onChange: (checked: boolean) => void;
}

function AutoplaySwitch({ id, label, checked, onChange }: AutoplaySwitchProps) {
  return (
    <div className="flex items-center gap-2">
      <input
        id={id}
        type="checkbox"
        role="switch"
        checked={checked}
        onChange={(event) => {
          onChange(event.target.checked);
        }}
        className="accent-primary size-4"
      />
      <label htmlFor={id} className="text-sm font-medium">
        {label}
      </label>
    </div>
  );
}

function SettingsFields({ settings }: { settings: Settings }) {
  const queryClient = useQueryClient();
  const { language } = settings;
  const levelLabel = `Nível em ${language.name.toLowerCase()}`;
  const [level, setLevel] = useState<CefrLevel>(language.cefr_level);
  const [interests, setInterests] = useState(settings.interests ?? "");
  const [limit, setLimit] = useState(costLimitInput(settings.daily_cost_limit_usd));
  const [limitError, setLimitError] = useState<string>();
  const [review, setReview] = useState<ReviewInputs>(() => reviewInputs(settings));
  const [autoplayTerm, setAutoplayTerm] = useState(settings.autoplay_term);
  const [autoplaySentence, setAutoplaySentence] = useState(settings.autoplay_sentence);
  const [reviewErrors, setReviewErrors] = useState<Partial<Record<ReviewField, string>>>({});
  const save = $api.useMutation("put", "/api/v1/settings", {
    onSuccess: async (saved) => {
      queryClient.setQueryData(SETTINGS_KEY, saved);
      // Limite de custo muda o aviso da lista; limiares mudam o domínio; limites mudam a sessão.
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: LIST_KEY }),
        queryClient.invalidateQueries({ queryKey: SESSION_KEY }),
      ]);
    },
  });

  const apiError = extractApiError(save.error);
  const errorFor = (field: string) =>
    apiError?.field === field ? messageFor(apiError) : undefined;
  const fieldErrorShown =
    apiError?.field !== undefined &&
    apiError.field !== null &&
    [
      "cefr_level",
      "interests",
      "daily_cost_limit_usd",
      ...REVIEW_FIELDS.map((spec) => spec.field),
    ].includes(apiError.field);
  const generalError = save.isError && !fieldErrorShown ? errorMessage(save.error) : undefined;

  function handleSubmit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    const parsedLimit = parseCostLimit(limit);
    const parsedReview = parseReviewInputs(review);
    setLimitError(
      parsedLimit === undefined ? messageFor({ code: "invalid_cost_limit" }) : undefined,
    );
    setReviewErrors(
      Object.fromEntries(
        Object.entries(parsedReview.errors ?? {}).map(([field, code]) => [
          field,
          messageFor({ code }),
        ]),
      ),
    );
    if (parsedLimit === undefined || parsedReview.values === undefined) return;
    const { new_cards_per_day, reviews_per_day, ...globalReview } = parsedReview.values;
    save.mutate(
      {
        body: {
          language: {
            language: language.language,
            cefr_level: level,
            new_cards_per_day,
            reviews_per_day,
          },
          interests: interests.trim() === "" ? null : interests,
          daily_cost_limit_usd: parsedLimit,
          ...globalReview,
          autoplay_term: autoplayTerm,
          autoplay_sentence: autoplaySentence,
        },
      },
      {
        onSuccess: (saved) => {
          setLimit(costLimitInput(saved.daily_cost_limit_usd));
          setReview(reviewInputs(saved));
          setAutoplayTerm(saved.autoplay_term);
          setAutoplaySentence(saved.autoplay_sentence);
          toast.success("Configurações salvas.");
        },
      },
    );
  }

  return (
    <form className="space-y-5" onKeyDown={preventImeEnter} onSubmit={handleSubmit} noValidate>
      <fieldset className="space-y-5 border-b pb-5">
        <legend className="pt-1 pr-2 text-lg font-semibold">Idioma: {language.name}</legend>
        <div className="space-y-2">
          <span className="text-sm font-medium">{levelLabel}</span>
          <Select
            items={CEFR_OPTIONS}
            value={level}
            onValueChange={(value) => {
              if (value) setLevel(value);
            }}
          >
            <SelectTrigger aria-label={levelLabel} className="w-full sm:w-32">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              {CEFR_OPTIONS.map((option) => (
                <SelectItem key={option.value} value={option.value}>
                  {option.label}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
          <p className="text-muted-foreground text-sm">
            Orienta a linguagem das definições e das frases de exemplo.
          </p>
        </div>

        {REVIEW_FIELDS.filter((spec) => spec.scope === "language").map((spec) => (
          <FormField
            key={spec.field}
            id={spec.field.replaceAll("_", "-")}
            label={spec.label}
            error={reviewErrors[spec.field] ?? errorFor(spec.field)}
          >
            {(props) => (
              <div className="space-y-1">
                <Input
                  {...props}
                  value={review[spec.field]}
                  onChange={(event) => {
                    const value = event.target.value;
                    setReview((current) => ({ ...current, [spec.field]: value }));
                  }}
                  inputMode={spec.field === "desired_retention" ? "decimal" : "numeric"}
                  autoComplete="off"
                  className="sm:w-32"
                />
                <p className="text-muted-foreground text-sm">{spec.help}</p>
              </div>
            )}
          </FormField>
        ))}
      </fieldset>

      <FormField id="interests" label="Interesses" error={errorFor("interests")}>
        {(props) => (
          <div className="space-y-1">
            <Textarea
              {...props}
              value={interests}
              onChange={(event) => {
                setInterests(event.target.value);
              }}
              maxLength={INTERESTS_MAX}
              rows={3}
              placeholder="Ex.: tecnologia, futebol, culinária"
            />
            <p className="text-muted-foreground text-right text-xs">
              {interests.length}/{INTERESTS_MAX}
            </p>
          </div>
        )}
      </FormField>

      <FormField
        id="daily-cost-limit"
        label="Limite diário de IA (US$)"
        error={limitError ?? errorFor("daily_cost_limit_usd")}
      >
        {(props) => (
          <Input
            {...props}
            value={limit}
            onChange={(event) => {
              setLimit(event.target.value);
            }}
            inputMode="decimal"
            autoComplete="off"
            className="sm:w-32"
          />
        )}
      </FormField>

      <fieldset className="space-y-5 border-t pt-5">
        <legend className="pt-1 pr-2 text-lg font-semibold">Revisão</legend>
        {REVIEW_FIELDS.filter((spec) => spec.scope === "global").map((spec) => (
          <FormField
            key={spec.field}
            id={spec.field.replaceAll("_", "-")}
            label={spec.label}
            error={reviewErrors[spec.field] ?? errorFor(spec.field)}
          >
            {(props) => (
              <div className="space-y-1">
                <Input
                  {...props}
                  value={review[spec.field]}
                  onChange={(event) => {
                    const value = event.target.value;
                    setReview((current) => ({ ...current, [spec.field]: value }));
                  }}
                  inputMode={spec.field === "desired_retention" ? "decimal" : "numeric"}
                  autoComplete="off"
                  className="sm:w-32"
                />
                <p className="text-muted-foreground text-sm">{spec.help}</p>
              </div>
            )}
          </FormField>
        ))}
      </fieldset>

      <fieldset className="space-y-3 border-t pt-5">
        <legend className="pt-1 pr-2 text-lg font-semibold">Áudio</legend>
        <AutoplaySwitch
          id="autoplay-term"
          label="Tocar o termo automaticamente"
          checked={autoplayTerm}
          onChange={setAutoplayTerm}
        />
        <AutoplaySwitch
          id="autoplay-sentence"
          label="Tocar a frase automaticamente"
          checked={autoplaySentence}
          onChange={setAutoplaySentence}
        />
        <p className="text-muted-foreground text-sm">
          Toca quando a frente do cartão aparece na revisão.
        </p>
      </fieldset>

      {generalError && (
        <p role="alert" className="text-destructive text-sm">
          {generalError}
        </p>
      )}
      <Button type="submit" disabled={save.isPending}>
        {save.isPending ? "Salvando…" : "Salvar"}
      </Button>
    </form>
  );
}

/** RF-017 e RF-018. */
export function SettingsForm() {
  const query = $api.useQuery("get", "/api/v1/settings");

  if (query.isPending) {
    return <p className="text-muted-foreground">Carregando…</p>;
  }
  if (query.isError) {
    return (
      <div role="alert" className="space-y-2">
        <p className="text-destructive">Não foi possível carregar as configurações.</p>
        <Button
          variant="outline"
          size="sm"
          onClick={() => {
            void query.refetch();
          }}
        >
          Tentar novamente
        </Button>
      </div>
    );
  }

  return (
    <div className="space-y-8">
      <section className="space-y-3">
        <h2 className="text-lg font-semibold">Uso de IA</h2>
        <SpendingSummary settings={query.data} />
      </section>
      <section className="space-y-3">
        <h2 className="text-lg font-semibold">Preferências</h2>
        <SettingsFields key={query.data.language.language} settings={query.data} />
      </section>
    </div>
  );
}
