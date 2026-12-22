import { CheckIcon, TriangleAlertIcon, XIcon } from "lucide-react";

import type { components } from "@/api/schema";
import { StatusPill } from "@/components/feedback/StatusPill";

import { NATURALNESS_LABELS, VERDICT_LABELS } from "./labels";

type TermVerdict = components["schemas"]["TermVerdict"];
type Naturalness = components["schemas"]["Naturalness"];

const VERDICT_STYLES = {
  good: { tone: "success", icon: CheckIcon },
  awkward: { tone: "warning", icon: TriangleAlertIcon },
  wrong: { tone: "danger", icon: XIcon },
} as const;

const NATURALNESS_VERDICTS: Record<Naturalness, TermVerdict> = {
  natural: "good",
  awkward: "awkward",
  forced: "wrong",
};

const PILL_CLASS = "px-2 py-[3px]";

export function VerdictPill({ verdict }: { verdict: TermVerdict }) {
  const { tone, icon } = VERDICT_STYLES[verdict];
  return (
    <StatusPill tone={tone} icon={icon} className={PILL_CLASS}>
      {VERDICT_LABELS[verdict]}
    </StatusPill>
  );
}

export function NaturalnessPill({ naturalness }: { naturalness: Naturalness }) {
  const { tone, icon } = VERDICT_STYLES[NATURALNESS_VERDICTS[naturalness]];
  return (
    <StatusPill tone={tone} icon={icon} className={PILL_CLASS}>
      {NATURALNESS_LABELS[naturalness]}
    </StatusPill>
  );
}
