"""Exceções do `reveal` e da dica do exercício."""


class ExerciseStale(Exception):
    """O exercício atual do cartão não é mais o que o cliente apresentou."""
