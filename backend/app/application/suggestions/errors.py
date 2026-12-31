class SuggestionUnavailable(Exception):
    """A IA falhou ou respondeu fora do schema depois das chamadas permitidas (RN-009)."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code
