import logging

from fastapi import Request
from starlette.exceptions import HTTPException
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from backend.observability import log_event


logger = logging.getLogger(__name__)


def error_code(status: int, detail: object) -> str:
    if status == 401:
        return "AUTH_INVALID_CREDENTIALS"
    if status == 403:
        return "FORBIDDEN"
    if status == 404:
        return "RESOURCE_NOT_FOUND"
    if status == 409:
        return "CONFLICT"
    if status == 422:
        return "VALIDATION_ERROR"
    if status == 429:
        return "RATE_LIMITED"
    if status == 503:
        return "SERVICE_UNAVAILABLE"
    return "INTERNAL_ERROR" if status >= 500 else "REQUEST_ERROR"


def envelope(
    request: Request, status: int, message: str, code: str | None = None
) -> dict:
    return {
        "error": {
            "code": code or error_code(status, message),
            "message": message,
            "request_id": getattr(request.state, "request_id", None),
        }
    }


async def http_exception_handler(request: Request, exc: HTTPException) -> JSONResponse:
    message = str(exc.detail) if isinstance(exc.detail, str) else "Request failed"
    return JSONResponse(
        status_code=exc.status_code,
        content=envelope(request, exc.status_code, message),
        headers=exc.headers,
    )


async def validation_exception_handler(
    request: Request, exc: RequestValidationError
) -> JSONResponse:
    return JSONResponse(
        status_code=422,
        content=envelope(request, 422, "Request validation failed"),
    )


async def unexpected_exception_handler(
    request: Request, exc: Exception
) -> JSONResponse:
    request_id = getattr(request.state, "request_id", None)
    logger.exception("Unhandled request failure request_id=%s", request_id)
    log_event(
        "error", "request_failed", request_id=request_id, error_type=type(exc).__name__
    )
    return JSONResponse(
        status_code=500,
        content=envelope(request, 500, "An unexpected error occurred"),
    )
