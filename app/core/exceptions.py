"""Custom domain and infrastructure exceptions."""


class AppError(Exception):
    """Base application exception."""


class AuthenticationError(AppError):
    """Raised when login, session, or token validation fails."""


class AuthorizationError(AppError):
    """Raised when a user lacks permission or branch access."""


class ValidationError(AppError):
    """Raised when input data violates business or schema rules."""


class ConflictError(AppError):
    """Raised when a scheduling clash or uniqueness conflict occurs."""


class NotFoundError(AppError):
    """Raised when a requested record does not exist."""


class DatabaseError(AppError):
    """Raised when a Supabase database operation fails."""


class SolverInfeasibleError(AppError):
    """Raised when OR-Tools CP-SAT cannot find a valid timetable."""

    def __init__(self, message: str, diagnostics: list[str] | None = None, suggestions: list[str] | None = None):
        super().__init__(message)
        self.diagnostics = diagnostics or []
        self.suggestions = suggestions or []
