import { ClockIcon, MergeIcon, PauseIcon, TriangleAlertIcon, XIcon } from "lucide-react";
import type { ReactNode } from "react";

import type { components } from "@/api/schema";
import { StatusPill } from "@/components/feedback/StatusPill";
import { StrengthBars } from "@/features/review/StrengthBars";

type Item = components["schemas"]["TermListItemResponse"];

const PILL = "gap-1 px-2 py-[3px] [&>svg]:stroke-[2.5]";

/** Selos só em situações especiais (RF-014); `null` quando o termo está em dia. */
function pills(item: Item): ReactNode[] {
  const list: ReactNode[] = [];
  if (item.status === "pending") {
    list.push(
      <StatusPill
        key="pending"
        tone="neutral"
        icon={ClockIcon}
        className={`${PILL} text-muted-foreground`}
      >
        Na fila
      </StatusPill>,
    );
  }
  if (item.status === "enriching") {
    list.push(
      <StatusPill key="enriching" tone="info" icon={ClockIcon} className={PILL}>
        Preparando…
      </StatusPill>,
    );
  }
  if (item.status === "failed") {
    list.push(
      <StatusPill key="failed" tone="danger" icon={XIcon} className={PILL}>
        Falhou
      </StatusPill>,
    );
  }
  if (item.status === "unrecognized") {
    list.push(
      <StatusPill key="unrecognized" tone="warning" icon={TriangleAlertIcon} className={PILL}>
        Não reconhecido
      </StatusPill>,
    );
  }
  if (item.merge_pending) {
    list.push(
      <StatusPill key="merge" tone="info" icon={MergeIcon} className={PILL}>
        Fusão pendente
      </StatusPill>,
    );
  }
  if (item.review?.suspended) {
    list.push(
      <StatusPill key="suspended" tone="neutral" icon={PauseIcon} className={PILL}>
        Suspenso
      </StatusPill>,
    );
  }
  return list;
}

/** Os selos tomam o lugar das barras de força. */
export function TermState({ item }: { item: Item }) {
  const special = pills(item);
  if (special.length > 0) {
    return <span className="flex flex-col items-end gap-1">{special}</span>;
  }
  return item.review ? <StrengthBars strength={item.review.strength} /> : null;
}
