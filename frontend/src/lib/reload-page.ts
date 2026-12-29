/** Em módulo próprio para os testes trocarem: o jsdom não deixa substituir `location.reload`. */
export function reloadPage(): void {
  window.location.reload();
}
