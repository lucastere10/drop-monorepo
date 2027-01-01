from __future__ import annotations

import httpx

# Cloud Run ends a request at 300s. This leaves room for the whole fallback chain.
REQUEST_TIMEOUT_SECONDS = 60


class ModelUnavailableError(Exception):
    """The requested model cannot be used right now (missing, 404, overloaded)."""

    def __init__(
        self,
        message: str,
        *,
        provider: str,
        model: str,
        retryable: bool = False,
        transient: bool | None = None,
        cause: Exception | None = None,
    ):
        super().__init__(message)
        self.provider = provider
        self.model = model
        # retryable: try this same model again now.
        # transient: the whole job may work if the queue runs it again later.
        self.retryable = retryable
        self.transient = retryable if transient is None else transient
        self.cause = cause


_NOT_FOUND_MARKERS = (
    "not found",
    "does not exist",
    "model_not_found",
    "not_found",
    "unknown model",
    "invalid model",
)
_KEY_MARKERS = ("api key not valid", "incorrect api key", "invalid api key")
_OVERLOAD_MARKERS = (
    "overloaded",
    "unavailable",
    "temporarily unavailable",
    "capacity",
    "rate limit",
    "too many requests",
)


def classify_http_error(
    exc: Exception,
    *,
    provider: str,
    model: str,
    status_code: int | None = None,
) -> ModelUnavailableError | None:
    """Map provider HTTP errors to ModelUnavailableError; None means do not fallback."""
    msg = str(exc).lower()
    code = status_code

    if isinstance(exc, httpx.TransportError) or isinstance(exc.__cause__, httpx.TransportError):
        # Timeout or dropped connection. Waiting again costs too much, so go to the next model.
        return ModelUnavailableError(
            f"Model unreachable: {provider}:{model}",
            provider=provider,
            model=model,
            retryable=False,
            transient=True,
            cause=exc,
        )

    if code == 404 or any(marker in msg for marker in _NOT_FOUND_MARKERS):
        return ModelUnavailableError(
            f"Model unavailable: {provider}:{model}",
            provider=provider,
            model=model,
            retryable=False,
            cause=exc,
        )
    if code in {401, 403} or any(marker in msg for marker in _KEY_MARKERS):
        # The key of this provider is wrong. The next model may be from another one.
        return ModelUnavailableError(
            f"Key refused: {provider}:{model}",
            provider=provider,
            model=model,
            retryable=False,
            cause=exc,
        )
    if code in {429, 500, 502, 503, 504, 529} or any(marker in msg for marker in _OVERLOAD_MARKERS):
        return ModelUnavailableError(
            f"Model overloaded: {provider}:{model}",
            provider=provider,
            model=model,
            retryable=True,
            cause=exc,
        )
    return None
