"""Plain errors the service layer raises. Only app/api knows which status code each one gets."""


class AppError(Exception):
    code = "error"

    def __init__(self, message: str):
        super().__init__(message)
        self.message = message


class NotFound(AppError):
    code = "not_found"


class Unauthorized(AppError):
    code = "unauthorized"


class Forbidden(AppError):
    code = "forbidden"


class Conflict(AppError):
    code = "conflict"


class RateLimited(AppError):
    code = "rate_limited"

    def __init__(self, retry_after: int):
        super().__init__("Too many requests. Please wait a moment and try again.")
        self.retry_after = retry_after


class Invalid(AppError):
    """Input that has the right shape but breaks a rule. `fields` maps field name to message."""

    code = "validation_failed"

    def __init__(self, message: str, fields: dict[str, str] | None = None):
        super().__init__(message)
        self.fields = fields or {}
