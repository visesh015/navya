"""Custom exceptions and FastAPI error envelope handlers for Policies."""

from __future__ import annotations

from typing import Any, Optional
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse


def resolve_request_id(raw_request_id: Optional[str]) -> str:
    """Validate optional X-Request-Id header or generate a safe fallback request ID."""
    if raw_request_id is None:
        return f"req_{uuid4().hex[:12]}"
    stripped = raw_request_id.strip()
    if not stripped or len(raw_request_id) > 128:
        raise InvalidHeaderException(
            message="Invalid request header",
            details=[
                {
                    "field": "header.X-Request-Id",
                    "issue": "Must be between 1 and 128 nonblank characters",
                }
            ],
        )
    return raw_request_id


def build_error_envelope(
    code: str,
    message: str,
    details: Optional[list[dict[str, str]]] = None,
    request_id: Optional[str] = None,
) -> dict[str, Any]:
    """Build the contract-compliant standard error response envelope."""
    return {
        "error": {
            "code": code,
            "message": message,
            "details": details or [],
        },
        "requestId": request_id or f"req_{uuid4().hex[:12]}",
    }


class PoliciesBaseException(Exception):
    """Base domain and transport exception for the Policies module."""

    status_code: int = 500
    code: str = "INTERNAL_ERROR"
    default_message: str = "An unexpected error occurred"

    def __init__(
        self,
        message: Optional[str] = None,
        details: Optional[list[dict[str, str]]] = None,
        code: Optional[str] = None,
        status_code: Optional[int] = None,
    ) -> None:
        self.message = message or self.default_message
        self.details = details or []
        if code is not None:
            self.code = code
        if status_code is not None:
            self.status_code = status_code
        super().__init__(self.message)


class InvalidHeaderException(PoliciesBaseException):
    status_code = 400
    code = "INVALID_HEADER"
    default_message = "Invalid request header"


class InvalidQueryException(PoliciesBaseException):
    status_code = 400
    code = "INVALID_QUERY"
    default_message = "Unsupported or invalid query parameter"


class MalformedQueryException(PoliciesBaseException):
    status_code = 400
    code = "MALFORMED_QUERY"
    default_message = "Malformed query or request format"


class UnauthenticatedException(PoliciesBaseException):
    status_code = 401
    code = "UNAUTHENTICATED"
    default_message = "Authentication credentials are missing or invalid"


class AccessDeniedException(PoliciesBaseException):
    status_code = 403
    code = "ACCESS_DENIED"
    default_message = "You do not have permission to perform this action"


class PoliciesValidationException(PoliciesBaseException):
    status_code = 422
    code = "VALIDATION_ERROR"
    default_message = "Validation failed"


class DependencyUnavailableException(PoliciesBaseException):
    status_code = 503
    code = "DEPENDENCY_UNAVAILABLE"
    default_message = "Required service dependency is unavailable"


class PoliciesInternalException(PoliciesBaseException):
    status_code = 500
    code = "INTERNAL_ERROR"
    default_message = "An unexpected internal error occurred"


def _extract_safe_request_id(request: Request) -> str:
    state_id = getattr(request.state, "request_id", None)
    if isinstance(state_id, str) and state_id.strip():
        return state_id
    header_id = request.headers.get("X-Request-Id")
    if isinstance(header_id, str):
        stripped = header_id.strip()
        if 1 <= len(header_id) <= 128 and stripped:
            return header_id
    return f"req_{uuid4().hex[:12]}"


async def policies_exception_handler(
    request: Request,
    exc: PoliciesBaseException,
) -> JSONResponse:
    """Convert PoliciesBaseException instances into standard error responses."""
    request_id = _extract_safe_request_id(request)
    payload = build_error_envelope(
        code=exc.code,
        message=exc.message,
        details=exc.details,
        request_id=request_id,
    )
    return JSONResponse(
        status_code=exc.status_code,
        content=payload,
        headers={"X-Request-Id": request_id},
    )


async def request_validation_exception_handler(
    request: Request,
    exc: RequestValidationError,
) -> JSONResponse:
    """Map FastAPI/Pydantic validation errors to the standard error envelope."""
    request_id = _extract_safe_request_id(request)
    details: list[dict[str, str]] = []
    has_extra_forbid = False
    has_header_error = False

    for err in exc.errors():
        loc = err.get("loc", ())
        field_parts = [str(part) for part in loc if part != "__root__"]
        field_name = ".".join(field_parts) if field_parts else "request"
        err_type = str(err.get("type", ""))
        if err_type == "extra_forbidden":
            has_extra_forbid = True
        if loc and str(loc[0]) == "header":
            has_header_error = True
        details.append(
            {
                "field": field_name,
                "issue": str(err.get("msg", "Invalid value")),
            }
        )

    if has_header_error:
        status_code = 400
        code = "INVALID_HEADER"
        message = "Invalid request header"
    elif has_extra_forbid:
        status_code = 400
        code = "INVALID_QUERY"
        message = "Unsupported query parameter"
    else:
        status_code = 422
        code = "VALIDATION_ERROR"
        message = "Validation failed"

    payload = build_error_envelope(
        code=code,
        message=message,
        details=details,
        request_id=request_id,
    )
    return JSONResponse(
        status_code=status_code,
        content=payload,
        headers={"X-Request-Id": request_id},
    )


async def unhandled_exception_handler(
    request: Request,
    _exc: Exception,
) -> JSONResponse:
    """Catch-all handler ensuring internal tracebacks are never exposed."""
    request_id = _extract_safe_request_id(request)
    payload = build_error_envelope(
        code="INTERNAL_ERROR",
        message="An unexpected internal error occurred",
        details=[],
        request_id=request_id,
    )
    return JSONResponse(
        status_code=500,
        content=payload,
        headers={"X-Request-Id": request_id},
    )


def register_policies_exception_handlers(app: FastAPI) -> None:
    """Register Policies module exception handlers on the FastAPI application."""
    app.add_exception_handler(PoliciesBaseException, policies_exception_handler)
    app.add_exception_handler(RequestValidationError, request_validation_exception_handler)
    app.add_exception_handler(Exception, unhandled_exception_handler)
