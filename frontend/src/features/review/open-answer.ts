let openAnswer = false;

/** Há uma resposta na tela, ainda sem nota: recarregar o app a perderia. */
export function hasOpenAnswer(): boolean {
  return openAnswer;
}

export function setOpenAnswer(value: boolean): void {
  openAnswer = value;
}
