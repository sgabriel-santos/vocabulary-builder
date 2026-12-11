import { useQuery } from "@tanstack/react-query";
import { useState, type SubmitEvent } from "react";
import { toast } from "sonner";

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
import { languageName, PRONUNCIATION_LABELS, type Language } from "@/features/languages/languages";
import { languagesQueryOptions } from "@/features/languages/useLanguages";
import { errorMessage } from "@/features/terms/error-messages";
import { FormField } from "@/features/terms/FormField";

import { REGISTER_LABELS, TERM_TYPE_LABELS } from "./labels";
import { useEditEnrichment } from "./useEnrichmentMutations";
import { preventImeEnter } from "@/lib/ime";

type Schemas = components["schemas"];
type TermType = Schemas["TermType"];
type Register = Schemas["Register"];
type SensePatch = Schemas["SensePatchRequest"];
type EnrichmentPatch = Schemas["EnrichmentPatchRequest"];

const TERM_TYPE_OPTIONS = Object.entries(TERM_TYPE_LABELS).map(([value, label]) => ({
  value: value as TermType,
  label,
}));
const KOREAN_TERM_TYPE_OPTIONS = TERM_TYPE_OPTIONS.filter(
  (option) => option.value !== "phrasal_verb",
);
const REGISTER_OPTIONS = Object.entries(REGISTER_LABELS).map(([value, label]) => ({
  value: value as Register,
  label,
}));

interface EnrichmentEditFormProps {
  termId: string;
  payload: Schemas["EnrichmentPayloadResponse"];
  language: Language;
  onDone: () => void;
}

/** RF-007: só definição/tradução por sentido, IPA, tipo e registro; envia apenas o que mudou. */
export function EnrichmentEditForm({ termId, payload, language, onDone }: EnrichmentEditFormProps) {
  const [senses, setSenses] = useState(() =>
    payload.senses.map(({ definition, definition_pt, translation_pt }) => ({
      definition,
      definition_pt: definition_pt ?? "",
      translation_pt,
    })),
  );
  const [ipa, setIpa] = useState(payload.pronunciation ?? "");
  const [termType, setTermType] = useState<TermType>(payload.term_type);
  const [register, setRegister] = useState<Register>(payload.register);
  const edit = useEditEnrichment(termId);
  const { data: languages } = useQuery(languagesQueryOptions());
  const termTypeOptions = language === "ko" ? KOREAN_TERM_TYPE_OPTIONS : TERM_TYPE_OPTIONS;
  const languageLower = languageName(language, languages).toLowerCase();

  function buildPatch(): EnrichmentPatch {
    const patch: EnrichmentPatch = {};
    const sensePatches: SensePatch[] = [];
    senses.forEach((sense, index) => {
      const original = payload.senses[index];
      if (!original) return;
      const changed: SensePatch = { index };
      if (sense.definition !== original.definition) changed.definition = sense.definition;
      if (sense.definition_pt !== (original.definition_pt ?? "")) {
        changed.definition_pt = sense.definition_pt;
      }
      if (sense.translation_pt !== original.translation_pt) {
        changed.translation_pt = sense.translation_pt;
      }
      if (Object.keys(changed).length > 1) sensePatches.push(changed);
    });
    if (sensePatches.length > 0) patch.senses = sensePatches;
    if (ipa !== (payload.pronunciation ?? "")) patch.pronunciation = ipa;
    if (termType !== payload.term_type) patch.term_type = termType;
    if (register !== payload.register) patch.register = register;
    return patch;
  }

  function handleSubmit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    const patch = buildPatch();
    if (Object.keys(patch).length === 0) {
      onDone();
      return;
    }
    edit.mutate(
      { params: { path: { term_id: termId } }, body: patch },
      {
        onSuccess: () => {
          toast.success("Enriquecimento atualizado.");
          onDone();
        },
      },
    );
  }

  function updateSense(
    index: number,
    field: "definition" | "definition_pt" | "translation_pt",
    value: string,
  ) {
    setSenses((current) =>
      current.map((sense, i) => (i === index ? { ...sense, [field]: value } : sense)),
    );
  }

  return (
    <form className="space-y-5" onKeyDown={preventImeEnter} onSubmit={handleSubmit} noValidate>
      {senses.map((sense, index) => (
        <fieldset key={index} className="space-y-3">
          <legend className="text-muted-foreground text-sm font-medium">Sentido {index + 1}</legend>
          <FormField
            id={`sense-${String(index)}-definition`}
            label={`Definição em ${languageLower}`}
          >
            {(props) => (
              <Textarea
                {...props}
                value={sense.definition}
                onChange={(event) => {
                  updateSense(index, "definition", event.target.value);
                }}
                maxLength={300}
                rows={2}
              />
            )}
          </FormField>
          <FormField id={`sense-${String(index)}-definition-pt`} label="Definição em português">
            {(props) => (
              <Textarea
                {...props}
                value={sense.definition_pt}
                onChange={(event) => {
                  updateSense(index, "definition_pt", event.target.value);
                }}
                maxLength={300}
                rows={2}
              />
            )}
          </FormField>
          <FormField id={`sense-${String(index)}-translation`} label="Tradução">
            {(props) => (
              <Input
                {...props}
                value={sense.translation_pt}
                onChange={(event) => {
                  updateSense(index, "translation_pt", event.target.value);
                }}
                maxLength={200}
              />
            )}
          </FormField>
        </fieldset>
      ))}

      <FormField id="ipa" label={PRONUNCIATION_LABELS[language]}>
        {(props) => (
          <Input
            {...props}
            value={ipa}
            onChange={(event) => {
              setIpa(event.target.value);
            }}
            maxLength={200}
            autoCapitalize="none"
            autoCorrect="off"
            spellCheck={false}
          />
        )}
      </FormField>

      <div className="flex flex-col gap-4 sm:flex-row">
        <div className="space-y-2 sm:flex-1">
          <span className="text-sm font-medium">Tipo</span>
          <Select
            items={termTypeOptions}
            value={termType}
            onValueChange={(value) => {
              if (value) setTermType(value);
            }}
          >
            <SelectTrigger aria-label="Tipo" className="w-full">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              {termTypeOptions.map((option) => (
                <SelectItem key={option.value} value={option.value}>
                  {option.label}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </div>
        <div className="space-y-2 sm:flex-1">
          <span className="text-sm font-medium">Registro</span>
          <Select
            items={REGISTER_OPTIONS}
            value={register}
            onValueChange={(value) => {
              if (value) setRegister(value);
            }}
          >
            <SelectTrigger aria-label="Registro" className="w-full">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              {REGISTER_OPTIONS.map((option) => (
                <SelectItem key={option.value} value={option.value}>
                  {option.label}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </div>
      </div>

      {edit.isError && (
        <p role="alert" className="text-destructive text-sm">
          {errorMessage(edit.error)}
        </p>
      )}
      <div className="flex gap-2">
        <Button type="submit" disabled={edit.isPending}>
          {edit.isPending ? "Salvando…" : "Salvar"}
        </Button>
        <Button type="button" variant="outline" onClick={onDone} disabled={edit.isPending}>
          Cancelar
        </Button>
      </div>
    </form>
  );
}
