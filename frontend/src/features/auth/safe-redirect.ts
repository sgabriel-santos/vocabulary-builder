/**
 * Aceita só caminhos internos ("/algo"). Recusa "//host" e "/\host", que o
 * navegador interpreta como outra origem (open redirect), e o próprio login, que
 * deixaria o usuário nele depois de entrar.
 */
export function isSafeRedirect(path: string): boolean {
  return (
    path.startsWith("/") &&
    !path.startsWith("//") &&
    !path.startsWith("/\\") &&
    !/^\/login\/?(?:[?#]|$)/.test(path)
  );
}
