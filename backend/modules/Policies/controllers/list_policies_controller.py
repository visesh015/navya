"""FastAPI controller for POL-API-002 List Policies."""

from __future__ import annotations

from typing import Any, Optional

from fastapi import APIRouter, Depends, Header, Query, Request
from fastapi.responses import JSONResponse
from pydantic import ValidationError

from modules.Policies.dependencies import (
    get_authorized_policy_list_caller,
    get_list_policies_service,
)
from modules.Policies.exceptions import (
    InvalidQueryException,
    MalformedQueryException,
    PoliciesValidationException,
    resolve_request_id,
)
from modules.Policies.models.policy_model import AuthenticatedCaller
from modules.Policies.schemas.list_policies_schema import (
    ErrorEnvelopeSchema,
    ListPoliciesQueryParams,
    ListPoliciesSuccessResponse,
)
from modules.Policies.services.list_policies_service import ListPoliciesService

ALLOWED_QUERY_PARAM_NAMES = frozenset({"status", "categoryId", "q", "page", "limit"})

router = APIRouter(tags=["Policies"])


def parse_list_policies_query(raw_query_items: list[tuple[str, str]]) -> ListPoliciesQueryParams:
    """Validate raw HTTP query key-value pairs against the POL-API-002 query schema."""
    seen_keys: set[str] = set()
    unknown_details: list[dict[str, str]] = []
    duplicate_details: list[dict[str, str]] = []
    raw_dict: dict[str, str] = {}

    for key, value in raw_query_items:
        if key not in ALLOWED_QUERY_PARAM_NAMES:
            unknown_details.append(
                {
                    "field": f"query.{key}",
                    "issue": "Unsupported query parameter",
                }
            )
            continue
        if key in seen_keys:
            duplicate_details.append(
                {
                    "field": f"query.{key}",
                    "issue": "Duplicate query parameter is not supported",
                }
            )
            continue
        seen_keys.add(key)
        raw_dict[key] = value

    if unknown_details:
        raise InvalidQueryException(
            message="Unsupported query parameter",
            details=unknown_details,
        )
    if duplicate_details:
        raise InvalidQueryException(
            message="Duplicate query parameter",
            details=duplicate_details,
        )

    try:
        return ListPoliciesQueryParams.model_validate(raw_dict)
    except ValidationError as exc:
        details: list[dict[str, str]] = []
        for err in exc.errors():
            loc = err.get("loc", ())
            field_name = ".".join(str(part) for part in loc) if loc else "query"
            details.append(
                {
                    "field": f"query.{field_name}" if not field_name.startswith("query.") else field_name,
                    "issue": str(err.get("msg", "Invalid query parameter")),
                }
            )
        raise PoliciesValidationException(
            message="Validation failed",
            details=details,
        ) from exc


def build_list_policies_json_response(
    result: ListPoliciesSuccessResponse,
    request_id: str,
) -> JSONResponse:
    """Serialize ListPoliciesSuccessResponse with X-Request-Id response header."""
    return JSONResponse(
        status_code=200,
        content=result.model_dump(mode="json", by_alias=True),
        headers={"X-Request-Id": request_id},
    )


@router.get(
    "/api/v1/policies",
    status_code=200,
    response_model=ListPoliciesSuccessResponse,
    summary="List Policies (POL-API-002)",
    description="Retrieve paginated policy summaries for authorized management callers.",
    responses={
        400: {"model": ErrorEnvelopeSchema, "description": "Invalid header, query, or malformed request"},
        401: {"model": ErrorEnvelopeSchema, "description": "Unauthenticated caller"},
        403: {"model": ErrorEnvelopeSchema, "description": "Access denied"},
        422: {"model": ErrorEnvelopeSchema, "description": "Query parameter validation failed"},
        500: {"model": ErrorEnvelopeSchema, "description": "Internal server error"},
        503: {"model": ErrorEnvelopeSchema, "description": "Required dependency unavailable"},
    },
)
async def list_policies(
    request: Request,
    status: Optional[str] = Query(
        default=None,
        description="Filter by policy status: ALL, DRAFT, PUBLISHED, ACTIVE, UPCOMING, EXPIRED",
    ),
    categoryId: Optional[str] = Query(
        default=None,
        description="Filter by policy category UUID",
    ),
    q: Optional[str] = Query(
        default=None,
        description="Case-insensitive search term against policy titles (1-200 chars)",
    ),
    page: Optional[str] = Query(
        default=None,
        description="Page number (minimum 1, default 1)",
    ),
    limit: Optional[str] = Query(
        default=None,
        description="Page size (1-100, default 20)",
    ),
    x_request_id: Optional[str] = Header(default=None, alias="X-Request-Id"),
    caller: AuthenticatedCaller = Depends(get_authorized_policy_list_caller),
    service: ListPoliciesService = Depends(get_list_policies_service),
) -> JSONResponse:
    """Handle GET /api/v1/policies requests by delegating to ListPoliciesService."""
    del status, categoryId, q, page, limit  # Documented for OpenAPI; parsed via raw_query_items.

    request_id = resolve_request_id(x_request_id)
    request.state.request_id = request_id

    body_bytes = await request.body()
    if body_bytes and body_bytes.strip():
        raise MalformedQueryException(
            message="Request body is not supported for GET /api/v1/policies",
            details=[{"field": "body", "issue": "GET requests must not include a body"}],
        )

    raw_query_items: list[tuple[str, str]] = list(request.query_params.multi_items())
    validated_query = parse_list_policies_query(raw_query_items)

    result = service.list_policies(
        caller=caller,
        query=validated_query,
        request_id=request_id,
    )
    return build_list_policies_json_response(result=result, request_id=request_id)
