"""One error shape for every failure: {"error": {"code": ..., "message": ...}}.

Codes are stable and machine-readable (the frontend switches on them); messages are short,
safe for users, and never contain provider details, keys, or raw LLM output.
"""

import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from app.llm.base import LLMError, LLMErrorKind
from app.services.itinerary_service import InvalidLLMResponseError

logger = logging.getLogger(__name__)


class FieldIssue(BaseModel):
    path: str
    message: str


class ErrorBody(BaseModel):
    code: str
    message: str
    fields: list[FieldIssue] | None = None


class ErrorResponse(BaseModel):
    error: ErrorBody


_LLM_ERRORS: dict[LLMErrorKind, tuple[int, str, str]] = {
    LLMErrorKind.NOT_CONFIGURED: (503, "llm_not_configured", "The AI service is not set up."),
    LLMErrorKind.AUTH: (503, "llm_not_configured", "The AI service is not set up."),
    LLMErrorKind.RATE_LIMITED: (
        429,
        "rate_limited",
        "The AI is busy right now. Try again in a minute.",
    ),
    LLMErrorKind.TIMEOUT: (504, "upstream_timeout", "The AI took too long to answer."),
    LLMErrorKind.BAD_REQUEST: (502, "upstream_error", "The AI service returned an error."),
    LLMErrorKind.UPSTREAM: (502, "upstream_error", "The AI service returned an error."),
}

# Documented on routes so they appear in the OpenAPI spec (and generated frontend types).
ERROR_RESPONSES: dict[int | str, dict[str, object]] = {
    status: {"model": ErrorResponse}
    for status in sorted({422, *(entry[0] for entry in _LLM_ERRORS.values())})
}


def error_json(status: int, code: str, message: str, **extra: object) -> JSONResponse:
    body = ErrorBody(code=code, message=message, **extra)  # type: ignore[arg-type]
    return JSONResponse(
        status_code=status,
        content=ErrorResponse(error=body).model_dump(exclude_none=True),
    )


def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(RequestValidationError)
    async def on_validation_error(_: Request, exc: RequestValidationError) -> JSONResponse:
        fields = [
            FieldIssue(
                path=".".join(str(p) for p in issue["loc"] if p != "body"), message=issue["msg"]
            )
            for issue in exc.errors()
        ]
        return error_json(422, "invalid_request", "Some fields are invalid.", fields=fields)

    @app.exception_handler(LLMError)
    async def on_llm_error(_: Request, exc: LLMError) -> JSONResponse:
        status, code, message = _LLM_ERRORS[exc.kind]
        logger.error("LLM call failed (%s): %s", exc.kind, exc.message)
        return error_json(status, code, message)

    @app.exception_handler(InvalidLLMResponseError)
    async def on_invalid_output(_: Request, exc: InvalidLLMResponseError) -> JSONResponse:
        logger.error("%s", exc)
        return error_json(
            502, "invalid_response", "The AI's answer wasn't a usable itinerary. Try again."
        )
