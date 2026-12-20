"""Consistent JSON exception handlers for the FastAPI application."""

import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

logger = logging.getLogger(__name__)


def error_payload(code: str, message: str, status_code: int) -> dict[str, object]:
    """Build a uniform error response envelope."""
    return {
        "error": {
            "code": code,
            "message": message,
            "status_code": status_code,
        }
    }


def register_exception_handlers(app: FastAPI) -> None:
    """Attach standardized exception handlers to the app instance."""

    @app.exception_handler(StarletteHTTPException)
    async def http_exception_handler(
        _request: Request, exc: StarletteHTTPException
    ) -> JSONResponse:
        detail = exc.detail if isinstance(exc.detail, str) else "Request failed."
        return JSONResponse(
            status_code=exc.status_code,
            content=error_payload(
                code=f"http_{exc.status_code}",
                message=detail,
                status_code=exc.status_code,
            ),
            headers=exc.headers,
        )

    @app.exception_handler(RequestValidationError)
    async def validation_exception_handler(
        _request: Request, _exc: RequestValidationError
    ) -> JSONResponse:
        return JSONResponse(
            status_code=422,
            content=error_payload(
                code="validation_error",
                message="Request validation failed. Check query parameters and body fields.",
                status_code=422,
            ),
        )

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(request: Request, _exc: Exception) -> JSONResponse:
        logger.exception("Unhandled server error on %s %s", request.method, request.url.path)
        return JSONResponse(
            status_code=500,
            content=error_payload(
                code="internal_server_error",
                message="An unexpected internal error occurred.",
                status_code=500,
            ),
        )
