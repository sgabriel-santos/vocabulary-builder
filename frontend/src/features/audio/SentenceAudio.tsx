import type { components } from "@/api/schema";

import { AudioButton } from "./AudioButton";

type AudioRef = components["schemas"]["AudioRefOut"];

/** Ouvir e ouvir devagar (RF-008); só frases têm a tartaruga. */
export function SentenceAudio({ audio, label }: { audio: AudioRef | null; label: string }) {
  if (audio === null) return null;
  return (
    <span className="inline-flex items-center gap-0.5">
      <AudioButton audio={audio} label={label} variant="sentence" />
      <AudioButton audio={audio} label={label} variant="sentence" slow />
    </span>
  );
}
