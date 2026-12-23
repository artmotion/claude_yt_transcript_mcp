"""Fehler mit festem Code. Nur `code` und `message` verlassen den Server."""


class TranscriptError(Exception):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(f"{code}: {message}")
        self.code = code
        self.message = message
