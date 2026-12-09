class APIError(Exception):
    """Structured API error used across CreatorOS endpoints."""

    def __init__(self, status_code: int, error_code: str, message: str, details=None):
        super().__init__(message)
        self.status_code = status_code
        self.error_code = error_code
        self.message = message
        self.details = details or {}


class NotFoundError(APIError):
    def __init__(self, error_code: str, message: str):
        super().__init__(status_code=404, error_code=error_code, message=message)


class ConflictError(APIError):
    def __init__(self, error_code: str, message: str):
        super().__init__(status_code=409, error_code=error_code, message=message)
