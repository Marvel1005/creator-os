class AIError(Exception):
    """Base error for AI foundation failures. Never carries secrets."""

    status_code = 500
    code = "AI_ERROR"

    def __init__(self, message: str, details: dict | None = None):
        super().__init__(message)
        self.message = message
        self.details = details or {}


class ProviderError(AIError):
    status_code = 502
    code = "PROVIDER_ERROR"


class ProviderUnavailableError(AIError):
    status_code = 503
    code = "PROVIDER_UNAVAILABLE"


class ProviderTimeoutError(AIError):
    status_code = 504
    code = "PROVIDER_TIMEOUT"


class ProviderValidationError(AIError):
    status_code = 502
    code = "PROVIDER_VALIDATION_ERROR"


class StructuredOutputError(AIError):
    status_code = 422
    code = "STRUCTURED_OUTPUT_ERROR"


class BudgetExceededError(AIError):
    status_code = 402
    code = "BUDGET_EXCEEDED"


class InvalidInputError(AIError):
    status_code = 400
    code = "INVALID_INPUT"


class ProviderRateLimitError(AIError):
    status_code = 429
    code = "PROVIDER_RATE_LIMITED"
