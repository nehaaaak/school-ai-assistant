"""
Custom exception hierarchy.

Every exception here carries an `error_code` and `status_code` so the global
exception handlers in main.py can convert them into a consistent JSON shape
without needing to know about each exception type individually:

    {"error": <error_code>, "message": <human readable>, "details": {...}}
"""

from typing import Any


class AppException(Exception):
    """Base class for all application-raised exceptions."""

    error_code: str = "app_error"
    status_code: int = 500

    def __init__(self, message: str, details: dict[str, Any] | None = None):
        self.message = message
        self.details = details or {}
        super().__init__(message)


class AIServiceException(AppException):
    """Raised when the Gemini client fails (all keys exhausted, bad response, etc.)."""

    error_code = "ai_service_error"
    status_code = 503

    def __init__(self, message: str, provider: str = "unknown"):
        super().__init__(message, details={"provider": provider})


class ToolExecutionException(AppException):
    """Raised when an ERP tool (attendance, marks, fees, etc.) fails to execute."""

    error_code = "tool_execution_error"
    status_code = 502

    def __init__(self, message: str, tool_name: str = "unknown"):
        super().__init__(message, details={"tool": tool_name})


class StudentNotFoundException(AppException):
    """Raised when the given student_id has no matching record."""

    error_code = "student_not_found"
    status_code = 404

    def __init__(self, student_id: str):
        super().__init__(
            f"No student found with id '{student_id}'",
            details={"student_id": student_id},
        )


class RecordNotFoundException(AppException):
    """Raised when a tool query succeeds but returns no matching records."""

    error_code = "record_not_found"
    status_code = 404

    def __init__(self, message: str, resource: str = "unknown"):
        super().__init__(message, details={"resource": resource})


class InvalidQueryException(AppException):
    """Raised when the planner cannot map a query to any known intent/tool."""

    error_code = "invalid_query"
    status_code = 400

    def __init__(self, message: str = "Could not understand the request."):
        super().__init__(message)


class GuardrailException(AppException):
    """
    Raised by the input guardrail layer.

    status_code defaults to 400 (empty message, too long) but is overridden
    to 403 for security-relevant reasons like prompt injection attempts —
    see app/utils/guardrails.py.
    """

    error_code = "guardrail_violation"
    status_code = 400

    def __init__(self, message: str, reason: str = "unspecified", status_code: int | None = None):
        super().__init__(message, details={"reason": reason})
        if status_code is not None:
            self.status_code = status_code


class MemoryException(AppException):
    """Raised when reading/writing conversation or episodic memory fails."""

    error_code = "memory_error"
    status_code = 500   