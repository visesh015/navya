"""Python unit testing bridge invoked by Vitest via python_runner.js."""

from __future__ import annotations

import asyncio
import json
import os
import sys
import traceback
from datetime import date
from typing import Any, Optional
from unittest.mock import MagicMock, patch
from uuid import UUID

from pydantic import ValidationError

from modules.Policies.controllers.list_policies_controller import (
    build_list_policies_json_response,
    list_policies as controller_list_policies,
    parse_list_policies_query,
)
from modules.Policies.dependencies import (
    MOCK_IDENTITIES_BY_TOKEN,
    is_mock_auth_enabled,
    resolve_mock_caller,
)
from modules.Policies.exceptions import (
    PoliciesBaseException,
    build_error_envelope,
    resolve_request_id,
)
from modules.Policies.models.policy_model import (
    AuthenticatedCaller,
    CallerRole,
    PolicyListStatusFilter,
    PolicyReadProjection,
    PublicationStatus,
)
from modules.Policies.repositories.list_policies_repository import (
    InMemoryPolicyRepository,
)
from modules.Policies.schemas.list_policies_schema import (
    ListPoliciesQueryParams,
    ListPoliciesSuccessResponse,
    PolicySummaryResponse,
)
from modules.Policies.services.list_policies_service import (
    FixedOrganizationClock,
    ListPoliciesService,
    authorize_policy_list_caller,
)


def _parse_optional_uuid(value: Optional[str]) -> Optional[UUID]:
    return UUID(value) if value is not None else None


def _parse_optional_date(value: Optional[str]) -> Optional[date]:
    return date.fromisoformat(value) if value is not None else None


def _build_projection(data: dict[str, Any]) -> PolicyReadProjection:
    return PolicyReadProjection(
        policy_id=UUID(data["policyId"]),
        organization_id=UUID(data["organizationId"]),
        title=data["title"],
        category_id=UUID(data["categoryId"]),
        version_number=data["versionNumber"],
        publication_status=PublicationStatus(data["publicationStatus"]),
        resource_scope=data["resourceScope"],
        effective_start_date=_parse_optional_date(data.get("effectiveStartDate")),
        effective_end_date=_parse_optional_date(data.get("effectiveEndDate")),
        draft_id=_parse_optional_uuid(data.get("draftId")),
        version_id=_parse_optional_uuid(data.get("versionId")),
    )


def _serialize_projection(
    record: PolicyReadProjection,
    as_of_date: Optional[date] = None,
) -> dict[str, Any]:
    effective = record.resolve_effective_status(as_of_date) if as_of_date is not None else None
    return {
        "policyId": str(record.policy_id),
        "organizationId": str(record.organization_id),
        "title": record.title,
        "categoryId": str(record.category_id),
        "versionNumber": record.version_number,
        "publicationStatus": record.publication_status.value,
        "effectiveStatus": effective.value if effective is not None else None,
        "effectiveStartDate": (
            record.effective_start_date.isoformat() if record.effective_start_date else None
        ),
        "effectiveEndDate": (
            record.effective_end_date.isoformat() if record.effective_end_date else None
        ),
        "draftId": str(record.draft_id) if record.draft_id else None,
        "versionId": str(record.version_id) if record.version_id else None,
        "resourceScope": record.resource_scope,
    }


def _build_caller(data: dict[str, Any]) -> AuthenticatedCaller:
    return AuthenticatedCaller(
        user_id=UUID(data["userId"]),
        organization_id=_parse_optional_uuid(data.get("organizationId")),
        role=CallerRole(data["role"]),
        permissions=frozenset(data.get("permissions", [])),
        authorized_scopes=frozenset(data.get("authorizedScopes", [])),
        is_active=bool(data.get("isActive", True)),
        timezone=data.get("timezone", "UTC"),
    )


def _serialize_caller(caller: AuthenticatedCaller) -> dict[str, Any]:
    return {
        "userId": str(caller.user_id),
        "organizationId": str(caller.organization_id) if caller.organization_id else None,
        "role": caller.role.value,
        "permissions": sorted(caller.permissions),
        "authorizedScopes": sorted(caller.authorized_scopes),
        "isActive": caller.is_active,
        "timezone": caller.timezone,
    }


def _format_expected_exception(exc: Exception) -> dict[str, Any]:
    if isinstance(exc, PoliciesBaseException):
        return {
            "ok": False,
            "exception": {
                "type": type(exc).__name__,
                "message": exc.message,
                "statusCode": exc.status_code,
                "code": exc.code,
                "details": exc.details,
            },
        }
    if isinstance(exc, ValidationError):
        return {
            "ok": False,
            "exception": {
                "type": "ValidationError",
                "message": str(exc),
                "errors": [
                    {
                        "loc": [str(part) for part in err.get("loc", ())],
                        "msg": str(err.get("msg", "")),
                        "type": str(err.get("type", "")),
                    }
                    for err in exc.errors()
                ],
            },
        }
    return {
        "ok": False,
        "exception": {
            "type": type(exc).__name__,
            "message": str(exc),
        },
    }


def handle_model_construct_and_resolve(payload: dict[str, Any]) -> dict[str, Any]:
    record = _build_projection(payload["record"])
    as_of = _parse_optional_date(payload.get("asOfDate"))
    return {
        "projection": _serialize_projection(record, as_of),
        "effectiveStatus": (
            record.resolve_effective_status(as_of).value
            if as_of is not None and record.resolve_effective_status(as_of) is not None
            else None
        ),
    }


def handle_schema_validate_query(payload: dict[str, Any]) -> dict[str, Any]:
    validated = ListPoliciesQueryParams.model_validate(payload.get("query", {}))
    return validated.model_dump(mode="json", by_alias=True)


def handle_schema_validate_summary(payload: dict[str, Any]) -> dict[str, Any]:
    validated = PolicySummaryResponse.model_validate(payload["summary"])
    return validated.model_dump(mode="json", by_alias=True)


def handle_schema_validate_success_envelope(payload: dict[str, Any]) -> dict[str, Any]:
    validated = ListPoliciesSuccessResponse.model_validate(payload["envelope"])
    return validated.model_dump(mode="json", by_alias=True)


def handle_repository_list(payload: dict[str, Any]) -> dict[str, Any]:
    custom_records = payload.get("records")
    if custom_records is not None:
        repo = InMemoryPolicyRepository([_build_projection(item) for item in custom_records])
    else:
        repo = InMemoryPolicyRepository()

    before_snapshot = [_serialize_projection(r) for r in repo.records]
    as_of = date.fromisoformat(payload["asOfDate"])
    items, total = repo.list_policies(
        organization_id=UUID(payload["organizationId"]),
        authorized_scopes=frozenset(payload["authorizedScopes"]),
        status=PolicyListStatusFilter(payload.get("status", "ALL")),
        category_id=_parse_optional_uuid(payload.get("categoryId")),
        search_query=payload.get("searchQuery"),
        page=int(payload.get("page", 1)),
        limit=int(payload.get("limit", 20)),
        as_of_date=as_of,
    )
    after_snapshot = [_serialize_projection(r) for r in repo.records]

    return {
        "items": [_serialize_projection(item, as_of) for item in items],
        "total": total,
        "mutated": before_snapshot != after_snapshot,
    }


def handle_repository_isolation_check(payload: dict[str, Any]) -> dict[str, Any]:
    record_a = _build_projection(payload["recordA"])
    record_b = _build_projection(payload["recordB"])
    repo_one = InMemoryPolicyRepository([record_a])
    repo_two = InMemoryPolicyRepository([record_b])
    as_of = date.fromisoformat(payload["asOfDate"])

    items_one, total_one = repo_one.list_policies(
        organization_id=UUID(payload["organizationId"]),
        authorized_scopes=frozenset(payload["authorizedScopes"]),
        status=PolicyListStatusFilter.ALL,
        category_id=None,
        search_query=None,
        page=1,
        limit=20,
        as_of_date=as_of,
    )
    items_two, total_two = repo_two.list_policies(
        organization_id=UUID(payload["organizationId"]),
        authorized_scopes=frozenset(payload["authorizedScopes"]),
        status=PolicyListStatusFilter.ALL,
        category_id=None,
        search_query=None,
        page=1,
        limit=20,
        as_of_date=as_of,
    )
    return {
        "repoOneTitles": [item.title for item in items_one],
        "repoOneTotal": total_one,
        "repoTwoTitles": [item.title for item in items_two],
        "repoTwoTotal": total_two,
    }


def handle_service_list_with_mock_repo(payload: dict[str, Any]) -> dict[str, Any]:
    caller = _build_caller(payload["caller"])
    query = ListPoliciesQueryParams.model_validate(payload.get("query", {}))
    clock = FixedOrganizationClock(date.fromisoformat(payload["asOfDate"]))

    mock_repo = MagicMock()
    if payload.get("raiseRepoError"):
        mock_repo.list_policies.side_effect = RuntimeError(payload["raiseRepoError"])
    else:
        mock_records = [_build_projection(item) for item in payload.get("repoReturnItems", [])]
        mock_total = int(payload.get("repoReturnTotal", len(mock_records)))
        mock_repo.list_policies.return_value = (mock_records, mock_total)

    service = ListPoliciesService(repository=mock_repo, clock=clock)
    try:
        response = service.list_policies(
            caller=caller,
            query=query,
            request_id=payload.get("requestId", "req_unit_test"),
        )
    except PoliciesBaseException as exc:
        formatted = _format_expected_exception(exc)
        formatted["repoCalled"] = mock_repo.list_policies.called
        return formatted
    except RuntimeError as exc:
        if payload.get("raiseRepoError"):
            formatted = _format_expected_exception(exc)
            formatted["repoCalled"] = mock_repo.list_policies.called
            return formatted
        raise

    call_kwargs = (
        mock_repo.list_policies.call_args.kwargs
        if mock_repo.list_policies.called
        else None
    )
    serialized_kwargs = None
    if call_kwargs is not None:
        serialized_kwargs = {
            "organizationId": str(call_kwargs["organization_id"]),
            "authorizedScopes": sorted(call_kwargs["authorized_scopes"]),
            "status": call_kwargs["status"].value,
            "categoryId": str(call_kwargs["category_id"]) if call_kwargs["category_id"] else None,
            "searchQuery": call_kwargs["search_query"],
            "page": call_kwargs["page"],
            "limit": call_kwargs["limit"],
            "asOfDate": call_kwargs["as_of_date"].isoformat(),
        }

    return {
        "repoCalled": mock_repo.list_policies.called,
        "repoCallKwargs": serialized_kwargs,
        "response": response.model_dump(mode="json", by_alias=True),
    }


def handle_dependencies_check_env(payload: dict[str, Any]) -> dict[str, Any]:
    env_vars = payload.get("env", {})
    with patch.dict(os.environ, env_vars, clear=True):
        enabled = is_mock_auth_enabled()
        caller_result = None
        if payload.get("resolveAuthorization") is not None or payload.get("attemptResolve"):
            caller = resolve_mock_caller(payload.get("authorization"))
            if payload.get("enforcePolicyListAuthorization"):
                authorize_policy_list_caller(caller)
            caller_result = _serialize_caller(caller)
    return {
        "mockAuthEnabled": enabled,
        "caller": caller_result,
    }


def handle_dependencies_authorize_token(payload: dict[str, Any]) -> dict[str, Any]:
    token = payload["token"]
    caller = MOCK_IDENTITIES_BY_TOKEN[token]
    org_id, scopes = authorize_policy_list_caller(caller)
    return {
        "organizationId": str(org_id),
        "authorizedScopes": sorted(scopes),
        "caller": _serialize_caller(caller),
    }


def handle_controller_resolve_request_id(payload: dict[str, Any]) -> dict[str, Any]:
    resolved = resolve_request_id(payload.get("rawRequestId"))
    return {"requestId": resolved}


def handle_controller_build_error_envelope(payload: dict[str, Any]) -> dict[str, Any]:
    return build_error_envelope(
        code=payload["code"],
        message=payload["message"],
        details=payload.get("details"),
        request_id=payload.get("requestId"),
    )


def handle_controller_parse_query(payload: dict[str, Any]) -> dict[str, Any]:
    raw_items = [(item[0], item[1]) for item in payload.get("queryItems", [])]
    parsed = parse_list_policies_query(raw_items)
    return parsed.model_dump(mode="json", by_alias=True)


def handle_controller_delegate(payload: dict[str, Any]) -> dict[str, Any]:
    caller = MOCK_IDENTITIES_BY_TOKEN[payload.get("token", "mock-hr-authorized")]

    class _FakeQueryParams:
        def __init__(self, items: list[tuple[str, str]]) -> None:
            self._items = items

        def multi_items(self) -> list[tuple[str, str]]:
            return list(self._items)

    class _FakeState:
        request_id: Optional[str] = None

    class _FakeRequest:
        def __init__(self, query_items: list[tuple[str, str]], body_bytes: bytes) -> None:
            self.query_params = _FakeQueryParams(query_items)
            self._body_bytes = body_bytes
            self.state = _FakeState()

        async def body(self) -> bytes:
            return self._body_bytes

    raw_query_items = [(item[0], item[1]) for item in payload.get("queryItems", [])]
    body_text = payload.get("bodyText", "")
    fake_request = _FakeRequest(raw_query_items, body_text.encode("utf-8"))

    mock_service = MagicMock(spec=ListPoliciesService)
    expected_response = ListPoliciesSuccessResponse.model_validate(payload["serviceResponse"])
    mock_service.list_policies.return_value = expected_response

    json_response = asyncio.run(
        controller_list_policies(
            request=fake_request,
            x_request_id=payload.get("xRequestId"),
            caller=caller,
            service=mock_service,
        )
    )

    service_call_kwargs = mock_service.list_policies.call_args.kwargs
    return {
        "statusCode": json_response.status_code,
        "headerRequestId": json_response.headers.get("X-Request-Id"),
        "body": json.loads(json_response.body.decode("utf-8")),
        "serviceCalled": mock_service.list_policies.called,
        "serviceQuery": service_call_kwargs["query"].model_dump(mode="json", by_alias=True),
        "serviceRequestId": service_call_kwargs["request_id"],
        "serviceCallerUserId": str(service_call_kwargs["caller"].user_id),
    }


def handle_controller_build_json_response(payload: dict[str, Any]) -> dict[str, Any]:
    response_model = ListPoliciesSuccessResponse.model_validate(payload["response"])
    json_response = build_list_policies_json_response(
        result=response_model,
        request_id=payload["requestId"],
    )
    return {
        "statusCode": json_response.status_code,
        "headerRequestId": json_response.headers.get("X-Request-Id"),
        "body": json.loads(json_response.body.decode("utf-8")),
    }


ACTION_HANDLERS = {
    "model.construct_and_resolve": handle_model_construct_and_resolve,
    "schema.validate_query": handle_schema_validate_query,
    "schema.validate_summary": handle_schema_validate_summary,
    "schema.validate_success_envelope": handle_schema_validate_success_envelope,
    "repository.list": handle_repository_list,
    "repository.isolation_check": handle_repository_isolation_check,
    "service.list_with_mock_repo": handle_service_list_with_mock_repo,
    "dependencies.check_env": handle_dependencies_check_env,
    "dependencies.authorize_token": handle_dependencies_authorize_token,
    "controller.resolve_request_id": handle_controller_resolve_request_id,
    "controller.build_error_envelope": handle_controller_build_error_envelope,
    "controller.parse_query": handle_controller_parse_query,
    "controller.delegate": handle_controller_delegate,
    "controller.build_json_response": handle_controller_build_json_response,
}


def main() -> int:
    raw_input = sys.stdin.read()
    try:
        request_data = json.loads(raw_input)
        action = request_data["action"]
        payload = request_data.get("payload", {})
        handler = ACTION_HANDLERS.get(action)
        if handler is None:
            print(
                json.dumps(
                    {
                        "unexpected": True,
                        "errorType": "KeyError",
                        "message": f"Unknown bridge action: {action}",
                    }
                )
            )
            return 0
    except Exception as exc:
        print(
            json.dumps(
                {
                    "unexpected": True,
                    "errorType": type(exc).__name__,
                    "message": str(exc),
                    "traceback": traceback.format_exc(),
                }
            )
        )
        return 0

    try:
        result = handler(payload)
        if isinstance(result, dict) and "ok" in result and result["ok"] is False:
            print(json.dumps(result))
        else:
            print(json.dumps({"ok": True, "result": result}))
    except (PoliciesBaseException, ValidationError, ValueError) as expected_exc:
        print(json.dumps(_format_expected_exception(expected_exc)))
    except Exception as unexpected_exc:
        print(
            json.dumps(
                {
                    "unexpected": True,
                    "errorType": type(unexpected_exc).__name__,
                    "message": str(unexpected_exc),
                    "traceback": traceback.format_exc(),
                }
            )
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
