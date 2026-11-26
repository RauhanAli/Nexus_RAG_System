"""Structured API errors: every error response is {"error": {"code", "message", "details"}}."""
from typing import Any

from fastapi import Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse


class APIError(Exception):
    status_code = 400
    code = "bad_request"

    def __init__(self, message: str, *, details: Any = None, code: str | None = None, status_code: int | None = None):
        super().__init__(message)
        self.message = message
        self.details = details
        if code:
            self.code = code
        if status_code:
            self.status_code = status_code


class NotFound(APIError):
    status_code, code = 404, "not_found"


class Forbidden(APIError):
    status_code, code = 403, "forbidden"


class Unauthorized(APIError):
    status_code, code = 401, "unauthorized"


class Conflict(APIError):
    status_code, code = 409, "conflict"


class ProviderUnavailable(APIError):
    status_code, code = 424, "provider_unavailable"


def _body(code: str, message: str, details: Any = None) -> dict:
    return {"error": {"code": code, "message": message, "details": details}}


async def api_error_handler(_: Request, exc: APIError) -> JSONResponse:
    return JSONResponse(_body(exc.code, exc.message, exc.details), status_code=exc.status_code)


async def validation_error_handler(_: Request, exc: RequestValidationError) -> JSONResponse:
    details = [{"loc": list(e.get("loc", [])), "msg": e.get("msg")} for e in exc.errors()]
    return JSONResponse(_body("validation_error", "Request validation failed", details), status_code=422)
