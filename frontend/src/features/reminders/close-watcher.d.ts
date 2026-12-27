/** Ainda fora do `lib.dom`; no Chrome, é por onde chega o voltar do Android. */
declare class CloseWatcher {
  onclose: (() => void) | null;
  destroy(): void;
}
