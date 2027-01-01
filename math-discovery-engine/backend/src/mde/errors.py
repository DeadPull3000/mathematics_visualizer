"""
Error Handling
==============
Unexpected exceptions are logged in full on the server, together with a
short reference id. The client receives only that id: no exception text,
library internals or file paths.

Errors the user can fix (ValueError raised by parsers and validators) are
mapped to HTTP 400 in the routes with their human-written message intact.
"""

from __future__ import annotations

import logging
import uuid

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

log = logging.getLogger("math-engine.errors")


def new_error_id() -> str:
    return uuid.uuid4().hex[:12]


def internal_error_response(method: str, path: str, exc: Exception) -> JSONResponse:
    """Log an unexpected error in full, and return the 500 response that names it."""
    error_id = new_error_id()
    log.error(
        "Unhandled error %s on %s %s", error_id, method, path,
        exc_info=(type(exc), exc, exc.__traceback__),
    )
    return JSONResponse(
        status_code=500,
        content={
            "detail": f"An internal error occurred while computing this result (reference {error_id}).",
            "error_id": error_id,
        },
    )


async def _unhandled_exception(request: Request, exc: Exception) -> JSONResponse:
    return internal_error_response(request.method, request.url.path, exc)


def install_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(Exception, _unhandled_exception)
