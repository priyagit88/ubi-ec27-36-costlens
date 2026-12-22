"""Errors raised by services. Each carries the HTTP status the API answers with, so services stay free of
FastAPI while the response is still decided in one place (the handler in app.core.observability)."""


class ServiceError(Exception):
    status_code = 400

    def __init__(self, detail: str):
        super().__init__(detail)
        self.detail = detail


class AuthenticationError(ServiceError):
    status_code = 401


class PermissionDeniedError(ServiceError):
    status_code = 403


class NotFoundError(ServiceError):
    status_code = 404


class InvalidRequestError(ServiceError):
    status_code = 422


class ConflictError(ServiceError):
    status_code = 409


class AIUnavailableError(ServiceError):
    status_code = 503


class RateLimitedError(ServiceError):
    status_code = 429

    def __init__(self, detail: str, retry_after: int):
        super().__init__(detail)
        self.retry_after = retry_after       # seconds, sent as the Retry-After header
