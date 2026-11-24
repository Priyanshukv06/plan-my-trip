"""One error shape for every failure: {"error": {"code": ..., "message": ...}}.

Codes are stable and machine-readable (the frontend switches on them); messages are short,
safe for users, and never contain provider details, keys, or raw LLM output. The same body is
used for HTTP errors and for `error` events inside a stream.
"""

import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy.exc import SQLAlchemyError
from starlette.exceptions import HTTPException

from app.api.deps import DatabaseUnavailableError
from app.geo.base import GeocodeError
from app.limits import RateLimitExceededError
from app.llm.base import LLMError, LLMErrorKind
from app.services.itinerary_service import InvalidLLMResponseError
from app.services.weather import DestinationNotFoundError
from app.weather.open_meteo import WeatherError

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
_INVALID_OUTPUT = (502, "invalid_response", "The AI's answer wasn't a usable itinerary. Try again.")
_UNEXPECTED = (500, "internal_error", "Something went wrong on our side.")

# Documented on routes so they appear in the OpenAPI spec (and generated frontend types).
ERROR_RESPONSES: dict[int | str, dict[str, object]] = {
    status: {"model": ErrorResponse}
    for status in sorted({400, 408, 413, 422, 500, *(entry[0] for entry in _LLM_ERRORS.values())})
}


def describe_error(exc: Exception) -> tuple[int, ErrorBody]:
    """Map a domain exception to (HTTP status, safe error body), logging the details."""
    if isinstance(exc, LLMError):
        status, code, message = _LLM_ERRORS[exc.kind]
        logger.error("LLM call failed: kind=%s", exc.kind)
    elif isinstance(exc, RateLimitExceededError):
        status, code, message = (
            429,
            "too_many_requests",
            "The planner has reached its capacity. Please try later.",
        )
    elif isinstance(exc, SQLAlchemyError):
        status, code, message = 503, "storage_unavailable", "Storage is temporarily unavailable."
    elif isinstance(exc, InvalidLLMResponseError):
        status, code, message = _INVALID_OUTPUT
        logger.error("%s", exc)
    else:
        status, code, message = _UNEXPECTED
        logger.error("unexpected error: type=%s", type(exc).__name__)
    return status, ErrorBody(code=code, message=message)


def error_json(status: int, body: ErrorBody) -> JSONResponse:
    return JSONResponse(
        status_code=status, content=ErrorResponse(error=body).model_dump(exclude_none=True)
    )


class NotFoundError(Exception):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code, self.message = code, message


def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(Exception)
    async def on_unexpected(_: Request, exc: Exception) -> JSONResponse:
        return error_json(*describe_error(exc))

    @app.exception_handler(SQLAlchemyError)
    async def on_storage_error(_: Request, exc: SQLAlchemyError) -> JSONResponse:
        logger.error("storage failed: type=%s", type(exc).__name__)
        return error_json(
            503,
            ErrorBody(code="storage_unavailable", message="Storage is temporarily unavailable."),
        )

    @app.exception_handler(HTTPException)
    async def on_http_error(_: Request, exc: HTTPException) -> JSONResponse:
        response = error_json(
            exc.status_code,
            ErrorBody(
                code={
                    404: "not_found",
                    405: "method_not_allowed",
                    401: "unauthorized",
                    409: "conflict",
                }.get(exc.status_code, "invalid_request"),
                message={
                    401: "A valid management token is required.",
                    409: "The request conflicts with an existing save.",
                }.get(exc.status_code, "The request could not be processed."),
            ),
        )
        response.headers.update(exc.headers or {})
        return response

    @app.exception_handler(NotFoundError)
    async def on_not_found(_: Request, exc: NotFoundError) -> JSONResponse:
        return error_json(404, ErrorBody(code=exc.code, message=exc.message))

    @app.exception_handler(RateLimitExceededError)
    async def on_rate_limited(request: Request, exc: RateLimitExceededError) -> JSONResponse:
        client = request.client.host if request.client else "unknown"
        logger.warning("rate limit hit: client=%s scope=%s", client, exc.scope)
        message = (
            "The planner has reached today's limit. Please try again tomorrow."
            if exc.scope == "daily_cap"
            else "Too many requests. Please wait a moment and try again."
        )
        response = error_json(429, ErrorBody(code="too_many_requests", message=message))
        response.headers["Retry-After"] = str(exc.retry_after)
        return response

    @app.exception_handler(DestinationNotFoundError)
    async def on_no_destination(_: Request, exc: DestinationNotFoundError) -> JSONResponse:
        body = ErrorBody(code="destination_not_found", message="Couldn't find the destination.")
        return error_json(404, body)

    @app.exception_handler(WeatherError)
    async def on_weather_error(_: Request, exc: WeatherError) -> JSONResponse:
        logger.error("weather lookup failed: type=%s", type(exc).__name__)
        body = ErrorBody(code="weather_unavailable", message="Weather data isn't available now.")
        return error_json(502, body)

    @app.exception_handler(GeocodeError)
    async def on_geocode_error(_: Request, exc: GeocodeError) -> JSONResponse:
        logger.error("geocoding failed: type=%s", type(exc).__name__)
        body = ErrorBody(code="weather_unavailable", message="Weather data isn't available now.")
        return error_json(502, body)

    @app.exception_handler(DatabaseUnavailableError)
    async def on_no_db(_: Request, exc: DatabaseUnavailableError) -> JSONResponse:
        body = ErrorBody(code="storage_unavailable", message="Saving trips isn't available.")
        return error_json(503, body)

    @app.exception_handler(RequestValidationError)
    async def on_validation_error(_: Request, exc: RequestValidationError) -> JSONResponse:
        fields = [
            FieldIssue(
                path=".".join(str(p) for p in issue["loc"] if p != "body"), message=issue["msg"]
            )
            for issue in exc.errors()
        ]
        body = ErrorBody(code="invalid_request", message="Some fields are invalid.", fields=fields)
        return error_json(422, body)

    @app.exception_handler(LLMError)
    async def on_llm_error(_: Request, exc: LLMError) -> JSONResponse:
        return error_json(*describe_error(exc))

    @app.exception_handler(InvalidLLMResponseError)
    async def on_invalid_output(_: Request, exc: InvalidLLMResponseError) -> JSONResponse:
        return error_json(*describe_error(exc))
