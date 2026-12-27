import { Radio } from "@base-ui/react/radio";
import { RadioGroup } from "@base-ui/react/radio-group";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useBlocker, useLocation } from "@tanstack/react-router";
import { ChevronDownIcon } from "lucide-react";
import { useEffect, useState, type ReactNode, type SubmitEvent } from "react";
import { flushSync } from "react-dom";
import { toast } from "sonner";

import { $api, meQueryOptions } from "@/api/client";
import type { components } from "@/api/schema";
import { ErrorState } from "@/components/feedback/ErrorState";
import { DetailSkeleton } from "@/components/feedback/skeletons";
import { Button } from "@/components/ui/button";
import { Collapsible, CollapsibleContent, CollapsibleTrigger } from "@/components/ui/collapsible";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { LogoutButton } from "@/features/auth/LogoutButton";
import { formatUsd, formatUsdPrecise } from "@/features/enrichment/format";
import { cancelActivation } from "@/features/reminders/device";
import { ACTIVATION_ERROR } from "@/features/reminders/format";
import { remindersQueryOptions } from "@/features/reminders/queries";
import { useDevice } from "@/features/reminders/useDevice";
import { SESSION_KEY } from "@/features/review/session-query";
import { errorMessage, extractApiError, messageFor } from "@/features/terms/error-messages";
import { invalidateTerms } from "@/features/terms/useTermMutations";
import { preventImeEnter } from "@/lib/ime";
import { useIsDesktop } from "@/lib/useIsDesktop";

import { parseCostLimit } from "./cost-limit";
import { DiscardChangesDialog } from "./DiscardChangesDialog";
import { formValues, isDirty, mergeSaved, type FormValues } from "./form-values";
import { RemindersSection } from "./RemindersSection";
import { parseReviewInputs, REVIEW_FIELDS, type ReviewField } from "./review-settings";
import { SettingSwitch } from "./SettingSwitch";
import { hasUnsavedSettings, setUnsavedSettings } from "./unsaved-settings";

type Settings = components["schemas"]["SettingsResponse"];
type CefrLevel = components["schemas"]["CefrLevel"];

const CEFR_LEVELS: readonly CefrLevel[] = ["A1", "A2", "B1", "B2", "C1", "C2"];
const INTERESTS_MAX = 500;
const SETTINGS_KEY = ["get", "/api/v1/settings"] as const;
const COLUMN_CLASS = "flex min-w-0 flex-[1_1_23.75rem] flex-col gap-3.5 lg:gap-4";
const BAR_BUTTON_CLASS = "font-heading h-11.5 text-[0.9375rem]";

const fieldId = (field: ReviewField) => field.replaceAll("_", "-");

/** Campos na ordem da tela, para levar o foco ao primeiro com erro. */
const reviewTargets = (scope: "language" | "global") =>
  REVIEW_FIELDS.filter((spec) => spec.scope === scope).map((spec) => ({
    field: spec.field,
    id: fieldId(spec.field),
    advanced: scope === "global",
  }));
const FOCUS_ORDER = [
  ...reviewTargets("language"),
  { field: "interests", id: "interests", advanced: false },
  { field: "daily_cost_limit_usd", id: "daily-cost-limit", advanced: false },
  ...reviewTargets("global"),
];

// Ir para o login é sair ou sessão expirada: não há o que manter.
function shouldBlock({
  current,
  next,
}: {
  current: { pathname: string };
  next: { pathname: string };
}) {
  return next.pathname !== current.pathname && next.pathname !== "/login" && hasUnsavedSettings();
}

function SectionHeading({ title, subtitle }: { title: string; subtitle?: string }) {
  return (
    <div className="flex flex-col gap-0.5 text-left">
      <h2 className="font-heading text-lg font-bold">{title}</h2>
      {subtitle && <span className="text-muted-foreground text-sm">{subtitle}</span>}
    </div>
  );
}

function Section({ id, children }: { id?: string; children: ReactNode }) {
  return (
    <section id={id} className="bg-card flex scroll-mt-4 flex-col gap-4 rounded-xl border p-4.5">
      {children}
    </section>
  );
}

interface NumberSettingProps {
  id: string;
  label: string;
  help: string;
  value: string;
  inputMode: "numeric" | "decimal";
  error: string | undefined;
  onChange: (value: string) => void;
}

function NumberSetting({ id, label, help, error, onChange, ...input }: NumberSettingProps) {
  const helpId = `${id}-help`;
  const errorId = `${id}-error`;
  return (
    <div className="flex flex-col gap-2">
      <div className="flex items-center gap-3.5">
        <div className="flex min-w-0 flex-1 flex-col gap-0.5">
          <label htmlFor={id} className="text-[0.9375rem] font-bold">
            {label}
          </label>
          <span id={helpId} className="text-muted-foreground text-[0.8125rem] leading-[1.4]">
            {help}
          </span>
        </div>
        <Input
          {...input}
          id={id}
          aria-invalid={error ? true : undefined}
          aria-describedby={error ? `${helpId} ${errorId}` : helpId}
          autoComplete="off"
          className="h-11.5 w-19 flex-none px-2 text-center font-bold md:text-base"
          onChange={(event) => {
            onChange(event.target.value);
          }}
        />
      </div>
      {error && (
        <p id={errorId} className="text-destructive text-sm">
          {error}
        </p>
      )}
    </div>
  );
}

function SpendingSummary({ settings }: { settings: Settings }) {
  const spent = Number(settings.spent_today_usd);
  const limit = Number(settings.daily_cost_limit_usd);
  const percent = limit > 0 ? Math.min(100, (spent / limit) * 100) : spent > 0 ? 100 : 0;
  return (
    <div className="flex flex-col gap-1.5">
      <div className="flex flex-wrap justify-between gap-x-3 text-sm">
        <b>Gasto hoje</b>
        <span className="text-muted-foreground">
          {formatUsdPrecise(settings.spent_today_usd)} de {formatUsd(settings.daily_cost_limit_usd)}
        </span>
      </div>
      <div aria-hidden="true" className="bg-muted h-2.5 overflow-hidden rounded-full">
        {percent > 0 && (
          <div
            className="bg-primary h-full min-w-2.5 rounded-full"
            style={{ width: `${String(percent)}%` }}
          />
        )}
      </div>
      <span className="text-muted-foreground text-[0.8125rem]">
        Custo médio por termo:{" "}
        {settings.avg_cost_per_term_usd === null
          ? "—"
          : formatUsdPrecise(settings.avg_cost_per_term_usd)}
      </span>
    </div>
  );
}

function AccountSection() {
  const email = useQuery(meQueryOptions()).data?.email;
  return (
    <section className="bg-card flex items-center gap-3 rounded-xl border px-4.5 py-3.5">
      <div className="flex min-w-0 flex-1 flex-col">
        <h2 className="text-[0.9375rem] font-bold">Conta</h2>
        <span className="text-muted-foreground truncate text-sm">{email}</span>
      </div>
      <LogoutButton />
    </section>
  );
}

function SettingsFields({ settings }: { settings: Settings }) {
  const queryClient = useQueryClient();
  const isDesktop = useIsDesktop();
  const hash = useLocation({ select: (location) => location.hash });
  const { language } = settings;
  const [saved, setSaved] = useState<FormValues>(() => formValues(settings));
  const [values, setValues] = useState(saved);
  const [limitError, setLimitError] = useState<string>();
  const [reviewErrors, setReviewErrors] = useState<Partial<Record<ReviewField, string>>>({});
  const [advancedOpen, setAdvancedOpen] = useState(isDesktop);
  const account = useQuery(remindersQueryOptions()).data;
  const publicKey = account?.vapid_public_key;
  const device = useDevice();
  const save = $api.useMutation("put", "/api/v1/settings", {
    onSuccess: async (response) => {
      queryClient.setQueryData(SETTINGS_KEY, response);
      // Limite de custo muda o aviso da lista; limiares mudam o domínio; limites mudam a sessão.
      await Promise.all([
        invalidateTerms(queryClient),
        queryClient.invalidateQueries({ queryKey: remindersQueryOptions().queryKey }),
        queryClient.invalidateQueries({ queryKey: SESSION_KEY }),
      ]);
    },
  });
  const [seen, setSeen] = useState(settings);
  const [sent, setSent] = useState(saved);
  // Ativar o aparelho liga os lembretes no servidor, fora do formulário.
  if (settings !== seen) {
    setSeen(settings);
    if (
      settings.reminders_enabled !== seen.reminders_enabled ||
      settings.reminder_time !== seen.reminder_time
    ) {
      const { reminders, reminderTime } = formValues(settings);
      // Salvando, a mudança pode ser a resposta: editado é o que difere do envio.
      const base = save.isPending ? sent : saved;
      setSaved({ ...saved, reminders, reminderTime });
      setValues({
        ...values,
        reminders: values.reminders === base.reminders ? reminders : values.reminders,
        reminderTime:
          values.reminderTime === base.reminderTime ? reminderTime : values.reminderTime,
      });
    }
  }
  const dirty = isDirty(values, saved);
  const blocker = useBlocker({
    shouldBlockFn: shouldBlock,
    enableBeforeUnload: hasUnsavedSettings,
    withResolver: true,
  });

  useEffect(() => {
    setUnsavedSettings(dirty);
    return () => {
      setUnsavedSettings(false);
    };
  }, [dirty]);

  // O formulário só existe depois do carregamento, tarde demais para a rolagem do router.
  useEffect(() => {
    if (hash === "ai") document.getElementById("ai")?.scrollIntoView();
  }, [hash]);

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

  function set<Key extends keyof FormValues>(key: Key, value: FormValues[Key]) {
    setValues((current) => ({ ...current, [key]: value }));
  }

  /** Leva o foco ao primeiro campo com erro: com a barra fixa, ele pode estar fora da tela. */
  function revealError(fields: readonly (string | null | undefined)[]) {
    const first = FOCUS_ORDER.find((item) => fields.includes(item.field));
    if (!first) return;
    if (first.advanced) {
      flushSync(() => {
        setAdvancedOpen(true);
      });
    }
    document.getElementById(first.id)?.focus();
  }

  function discard() {
    setValues(saved);
    setLimitError(undefined);
    setReviewErrors({});
    save.reset();
  }

  function activateThisDevice(key: string) {
    void device.activate(key).then((result) => {
      if (result === "failed") toast.error(ACTIVATION_ERROR);
    });
  }

  function handleSubmit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    const parsedLimit = parseCostLimit(values.limit);
    const parsedReview = parseReviewInputs(values.review);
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
    revealError([
      ...Object.keys(parsedReview.errors ?? {}),
      ...(parsedLimit === undefined ? ["daily_cost_limit_usd"] : []),
    ]);
    if (parsedLimit === undefined || parsedReview.values === undefined) return;
    const { new_cards_per_day, reviews_per_day, ...globalReview } = parsedReview.values;
    const toggled = values.reminders !== saved.reminders;
    // O pedido do sistema precisa do toque em "Salvar": nada de `await` antes daqui.
    if (toggled && values.reminders && publicKey && device.status === "inactive") {
      activateThisDevice(publicKey);
    }
    // Uma ativação sem resposta não pode religar depois o que foi desligado.
    if (toggled && !values.reminders) cancelActivation();
    setSent(values);
    save.mutate(
      {
        body: {
          language: {
            language: language.language,
            cefr_level: values.level,
            new_cards_per_day,
            reviews_per_day,
          },
          interests: values.interests.trim() === "" ? null : values.interests,
          daily_cost_limit_usd: parsedLimit,
          ...globalReview,
          autoplay_term: values.autoplayTerm,
          autoplay_sentence: values.autoplaySentence,
          sound_effects: values.soundEffects,
          // Só o que mudou: uma tela desatualizada não desfaz o que o aparelho ligou.
          ...(toggled && { reminders_enabled: values.reminders }),
          ...(values.reminderTime !== saved.reminderTime && {
            reminder_time: values.reminderTime,
          }),
        },
      },
      {
        onSuccess: (response) => {
          const next = formValues(response);
          setSaved(next);
          // `values` é o do envio; `current` inclui o digitado enquanto salvava.
          setValues((current) => mergeSaved(current, values, next));
          toast.success("Configurações salvas.");
        },
        onError: (error) => {
          revealError([extractApiError(error)?.field]);
        },
      },
    );
  }

  const reviewFields = (scope: "language" | "global") =>
    REVIEW_FIELDS.filter((spec) => spec.scope === scope).map((spec) => (
      <NumberSetting
        key={spec.field}
        id={fieldId(spec.field)}
        label={spec.label}
        help={spec.help}
        value={values.review[spec.field]}
        inputMode={spec.field === "desired_retention" ? "decimal" : "numeric"}
        error={reviewErrors[spec.field] ?? errorFor(spec.field)}
        onChange={(value) => {
          setValues((current) => ({
            ...current,
            review: { ...current.review, [spec.field]: value },
          }));
        }}
      />
    ));

  const interestsError = errorFor("interests");

  // Sem chave pública o servidor não envia avisos: o bloco não aparece.
  const reminders = publicKey ? (
    <Section>
      <RemindersSection
        enabled={values.reminders}
        time={values.reminderTime}
        timeZone={account.time_zone}
        deviceStatus={values.reminders && saved.reminders ? device.status : undefined}
        onEnabledChange={(enabled) => {
          set("reminders", enabled);
        }}
        onTimeChange={(time) => {
          set("reminderTime", time);
        }}
        onActivate={() => {
          activateThisDevice(publicKey);
        }}
      />
    </Section>
  ) : null;

  return (
    <form
      className="flex flex-col gap-3.5 lg:min-h-[calc(100dvh-7.5rem)] lg:gap-4.5"
      onKeyDown={preventImeEnter}
      onSubmit={handleSubmit}
      noValidate
    >
      <div className="flex flex-wrap items-start gap-3.5 lg:gap-6">
        <div className={COLUMN_CLASS}>
          <Section>
            <SectionHeading title={language.name} subtitle="Valem só para este idioma" />
            <div className="flex flex-col gap-2">
              <b className="text-[0.9375rem]">Seu nível</b>
              <RadioGroup
                aria-label={`Nível em ${language.name.toLowerCase()}`}
                aria-describedby="level-help"
                value={values.level}
                onValueChange={(value) => {
                  set("level", value);
                }}
                className="bg-muted grid grid-cols-6 rounded-[0.75rem] p-[3px]"
              >
                {CEFR_LEVELS.map((level) => (
                  <Radio.Root
                    key={level}
                    value={level}
                    nativeButton
                    render={<button type="button" />}
                    className="text-muted-foreground data-checked:bg-card data-checked:text-foreground focus-visible:ring-ring relative h-10 rounded-[0.625rem] text-[0.9375rem] font-bold outline-none after:absolute after:inset-x-0 after:-inset-y-0.5 focus-visible:ring-3 data-checked:shadow-[0_1px_2px_rgb(34_24_79/0.12)]"
                  >
                    {level}
                  </Radio.Root>
                ))}
              </RadioGroup>
              <span id="level-help" className="text-muted-foreground text-[0.8125rem]">
                Orienta a linguagem das definições e das frases de exemplo.
              </span>
            </div>
            {reviewFields("language")}
          </Section>

          <Section>
            <h2 id="interests-title" className="font-heading text-lg font-bold">
              Interesses
            </h2>
            <div className="flex flex-col gap-1.5">
              <span id="interests-help" className="text-muted-foreground text-sm">
                A IA usa estes temas nas frases de exemplo.
              </span>
              <Textarea
                id="interests"
                aria-labelledby="interests-title"
                aria-describedby={
                  interestsError ? "interests-help interests-error" : "interests-help"
                }
                aria-invalid={interestsError ? true : undefined}
                value={values.interests}
                onChange={(event) => {
                  set("interests", event.target.value);
                }}
                maxLength={INTERESTS_MAX}
                placeholder="Ex.: tecnologia, futebol, culinária"
                className="min-h-18.5 md:text-base"
              />
              <span className="text-muted-foreground self-end text-xs">
                {values.interests.length}/{INTERESTS_MAX}
              </span>
              {interestsError && (
                <p id="interests-error" className="text-destructive text-sm">
                  {interestsError}
                </p>
              )}
            </div>
          </Section>

          <Section>
            <h2 className="font-heading text-lg font-bold">Áudio</h2>
            <div className="flex flex-col gap-1">
              <SettingSwitch
                id="autoplay-term"
                label="Tocar o termo ao abrir o cartão"
                checked={values.autoplayTerm}
                onChange={(checked) => {
                  set("autoplayTerm", checked);
                }}
              />
              <SettingSwitch
                id="autoplay-sentence"
                label="Tocar a frase ao abrir o cartão"
                checked={values.autoplaySentence}
                onChange={(checked) => {
                  set("autoplaySentence", checked);
                }}
              />
              <SettingSwitch
                id="sound-effects"
                label="Efeitos sonoros"
                help="Ao acertar, errar e bater a meta do dia."
                checked={values.soundEffects}
                onChange={(checked) => {
                  set("soundEffects", checked);
                }}
              />
            </div>
          </Section>

          {!isDesktop && reminders}
        </div>

        <div className={COLUMN_CLASS}>
          {isDesktop && reminders}

          <Section id="ai">
            <h2 className="font-heading text-lg font-bold">Uso de IA</h2>
            <SpendingSummary settings={settings} />
            <NumberSetting
              id="daily-cost-limit"
              label="Limite diário (US$)"
              help="Ao atingir, os termos esperam até amanhã."
              value={values.limit}
              inputMode="decimal"
              error={limitError ?? errorFor("daily_cost_limit_usd")}
              onChange={(value) => {
                set("limit", value);
              }}
            />
          </Section>

          <Section>
            <Collapsible open={advancedOpen} onOpenChange={setAdvancedOpen}>
              <h2>
                <CollapsibleTrigger className="group/advanced focus-visible:ring-ring flex w-full items-center gap-3 rounded-lg text-left outline-none focus-visible:ring-3">
                  <span className="flex flex-1 flex-col gap-0.5">
                    <span className="font-heading text-lg font-bold">Avançado</span>
                    <span className="text-muted-foreground text-sm">
                      Retenção, dominado e problemático
                    </span>
                  </span>
                  <ChevronDownIcon
                    aria-hidden="true"
                    className="text-muted-foreground size-5 shrink-0 group-data-panel-open/advanced:rotate-180"
                  />
                </CollapsibleTrigger>
              </h2>
              <CollapsibleContent className="flex flex-col gap-4 pt-4">
                {reviewFields("global")}
              </CollapsibleContent>
            </Collapsible>
          </Section>

          <AccountSection />
        </div>
      </div>

      {dirty && (
        <>
          {/* Reserva no celular a altura da barra fixa. */}
          <div aria-hidden="true" className="h-16 lg:hidden" />
          <div className="bg-card fixed inset-x-0 bottom-[calc(72px+env(safe-area-inset-bottom))] z-10 flex flex-wrap items-center gap-2 border-t px-4 py-3 lg:sticky lg:bottom-6 lg:mt-auto lg:gap-2.5 lg:rounded-xl lg:border">
            {generalError && (
              <p role="alert" className="text-danger-text w-full text-sm font-semibold">
                {generalError}
              </p>
            )}
            <p role="status" className="min-w-0 flex-1 text-sm font-semibold">
              Alterações não salvas
            </p>
            <Button
              variant="outline"
              className={`${BAR_BUTTON_CLASS} border-2 px-3.5`}
              disabled={save.isPending}
              onClick={discard}
            >
              Descartar
            </Button>
            <Button type="submit" className={`${BAR_BUTTON_CLASS} px-5`} disabled={save.isPending}>
              {save.isPending ? "Salvando…" : "Salvar"}
            </Button>
          </div>
        </>
      )}

      <DiscardChangesDialog
        open={blocker.status === "blocked"}
        onCancel={() => {
          blocker.reset?.();
        }}
        onConfirm={() => {
          blocker.proceed?.();
        }}
      />
    </form>
  );
}

/** RF-022 e RF-023. */
export function SettingsForm() {
  const query = $api.useQuery("get", "/api/v1/settings");

  if (query.data) {
    return <SettingsFields key={query.data.language.language} settings={query.data} />;
  }
  // "Conta" fica disponível mesmo sem as configurações, para dar como sair.
  return (
    <div className="flex flex-col gap-3.5">
      {query.isError ? (
        <ErrorState
          what="as configurações"
          onRetry={() => {
            void query.refetch();
          }}
        />
      ) : (
        <DetailSkeleton />
      )}
      <AccountSection />
    </div>
  );
}
