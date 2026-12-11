import type { KeyboardEvent } from "react";

export function preventImeEnter(event: KeyboardEvent<HTMLFormElement>) {
  // Safari envia o Enter que confirma a composição depois do compositionend, com isComposing false.
  // eslint-disable-next-line @typescript-eslint/no-deprecated
  if (event.key === "Enter" && (event.nativeEvent.isComposing || event.keyCode === 229)) {
    event.preventDefault();
  }
}

export function textLength(text: string) {
  return text.normalize("NFC").length;
}
