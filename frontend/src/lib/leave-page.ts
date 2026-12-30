/** Sai do app para um endereço de fora; isolado para os testes. */
export function leavePage(url: string): void {
  window.location.assign(url);
}
