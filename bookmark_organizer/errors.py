"""Errors the CLI prints without a traceback."""


class AppError(Exception):
    """A problem the person running the tool can fix."""


class TransientError(AppError):
    """A network failure that is worth retrying."""


class ModelOutputError(AppError):
    """Grok replied, but the body was not the JSON we asked for."""


class HttpStatusError(AppError):
    """The API returned an HTTP error we will not retry."""

    def __init__(self, status: int, body: str, message: str) -> None:
        super().__init__(message)
        self.status = status
        self.body = body
