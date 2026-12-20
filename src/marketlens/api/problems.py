"""Errors as RFC 9457 problem details, with a request id (TRD section 8, "Conventions")."""

import uuid
from typing import Any

import structlog
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, Field
from starlette.exceptions import HTTPException as StarletteHTTPException

PROBLEM_JSON = "application/problem+json"
REQUEST_ID_HEADER = "X-Request-ID"


class FieldProblem(BaseModel):
    """One parameter or body field that did not validate."""

    where: str = Field(examples=["query.limit"])
    message: str = Field(examples=["Input should be less than or equal to 200"])


class Problem(BaseModel):
    """Every error body of the API (RFC 9457)."""

    type: str = Field(examples=["about:blank"])
    title: str = Field(examples=["Not found"])
    status: int = Field(examples=[404])
    detail: str = Field(examples=["no company in the universe has the ticker 'ZZZZ'"])
    request_id: str = Field(description="The `X-Request-ID` of the response")
    errors: list[FieldProblem] | None = Field(
        default=None, description="On a validation error: what was wrong, field by field"
    )
    failed: list[str] | None = Field(
        default=None, description="On a 503 of `/ready`: the checks that failed"
    )


class ProblemError(Exception):
    """A domain error with the status it maps to; the handler turns it into problem JSON."""

    def __init__(
        self,
        status: int,
        title: str,
        detail: str,
        *,
        headers: dict[str, str] | None = None,
        extra: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(f"{status} {title}: {detail}")
        self.status, self.title, self.detail = status, title, detail
        self.headers, self.extra = headers or {}, extra or {}


def request_id_of(request: Request) -> str:
    """The id of this request: the caller's `X-Request-ID` if it sent one, else a new one."""
    found: str | None = getattr(request.state, "request_id", None)
    if found is None:
        found = request.headers.get(REQUEST_ID_HEADER) or uuid.uuid4().hex
        request.state.request_id = found
    return found


def problem(
    request: Request,
    status: int,
    title: str,
    detail: str,
    headers: dict[str, str] | None = None,
    **extra: Any,
) -> JSONResponse:
    body = {
        "type": "about:blank",
        "title": title,
        "status": status,
        "detail": detail,
        "request_id": request_id_of(request),
        **extra,
    }
    return JSONResponse(body, status_code=status, media_type=PROBLEM_JSON, headers=headers)


# --------------------------------------------------------------------------------------
# What the OpenAPI schema says about errors (spec read-api.md 6)
# --------------------------------------------------------------------------------------


def problem_responses(descriptions: dict[int, str]) -> dict[int | str, dict[str, Any]]:
    """The `responses` of a route or router: each error status as problem JSON.

    Written out instead of `{"model": Problem}`, which FastAPI would document as
    `application/json`. Naming 422 here also replaces FastAPI's own validation error schema,
    which this API never sends.
    """
    return {
        status: {
            "description": description,
            "content": {PROBLEM_JSON: {"schema": {"$ref": "#/components/schemas/Problem"}}},
        }
        for status, description in descriptions.items()
    }


def add_problem_schema(schema: dict[str, Any]) -> None:
    """Put `Problem` into the components that `problem_responses` points at."""
    schemas = schema.setdefault("components", {}).setdefault("schemas", {})
    definition = Problem.model_json_schema(ref_template="#/components/schemas/{model}")
    schemas.update(definition.pop("$defs"))
    schemas["Problem"] = definition


def install(app: FastAPI) -> None:
    """Request ids on every response, and problem JSON for every kind of error."""

    @app.middleware("http")
    async def request_id_middleware(request: Request, call_next: Any) -> Response:
        request_id = request_id_of(request)
        structlog.contextvars.bind_contextvars(request_id=request_id)
        try:
            response: Response = await call_next(request)
        finally:
            structlog.contextvars.unbind_contextvars("request_id")
        response.headers[REQUEST_ID_HEADER] = request_id
        return response

    @app.exception_handler(ProblemError)
    async def handle_problem(request: Request, exc: ProblemError) -> JSONResponse:
        return problem(request, exc.status, exc.title, exc.detail, exc.headers, **exc.extra)

    @app.exception_handler(StarletteHTTPException)
    async def handle_http(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        # The headers matter: a 405 must say in `Allow` which methods the route has.
        headers = dict(exc.headers) if exc.headers else None
        return problem(request, exc.status_code, "HTTP error", str(exc.detail), headers)

    @app.exception_handler(RequestValidationError)
    async def handle_validation(request: Request, exc: RequestValidationError) -> JSONResponse:
        errors = [
            {"where": ".".join(str(part) for part in e["loc"]), "message": e["msg"]}
            for e in exc.errors()
        ]
        return problem(request, 422, "Invalid request", "the request is not valid", errors=errors)

    @app.exception_handler(Exception)
    async def handle_unexpected(request: Request, exc: Exception) -> JSONResponse:
        """A bug or a lost database. Starlette raises it again after this, so it is logged.

        The answer says nothing about the cause. It leaves outside the request-id middleware,
        so the id header is set here.
        """
        headers = {REQUEST_ID_HEADER: request_id_of(request)}
        return problem(request, 500, "Internal error", "the server failed", headers)
