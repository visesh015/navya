"""Business service layer for POL-API-002 List Policies."""

from __future__ import annotations

from datetime import date, datetime, timezone
from typing import Optional, Protocol
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from modules.Policies.exceptions import AccessDeniedException
from modules.Policies.models.policy_model import (
    AuthenticatedCaller,
    CallerRole,
    PolicyReadProjection,
)
from modules.Policies.repositories.list_policies_repository import (
    PolicyRepositoryProtocol,
)
from modules.Policies.schemas.list_policies_schema import (
    ListPoliciesDataResponse,
    ListPoliciesQueryParams,
    ListPoliciesSuccessResponse,
    PaginationMetaResponse,
    PolicySummaryResponse,
)

# Provisional local mock permission identifier; verify against canonical shared RBAC before production.
POLICY_LIST_PERMISSION = "policies:policy:list"

ALLOWED_POLICY_LIST_ROLES = frozenset(
    {
        CallerRole.HR,
        CallerRole.ADMIN,
        CallerRole.SUPER_ADMIN,
    }
)


class OrganizationClock(Protocol):
    """Clock abstraction providing the current organization-local date."""

    def today_for_organization(
        self,
        organization_id: UUID,
        timezone_name: str = "UTC",
    ) -> date:
        """Return the current date in the organization's local timezone."""


class SystemOrganizationClock:
    """Default system clock with safe UTC fallback when tzdata is unavailable."""

    def today_for_organization(
        self,
        organization_id: UUID,
        timezone_name: str = "UTC",
    ) -> date:
        del organization_id
        if timezone_name.upper() == "UTC":
            return datetime.now(timezone.utc).date()
        try:
            tz = ZoneInfo(timezone_name)
            return datetime.now(tz).date()
        except ZoneInfoNotFoundError:
            return datetime.now(timezone.utc).date()


class FixedOrganizationClock:
    """Deterministic clock for local verification and unit tests."""

    def __init__(self, fixed_date: date) -> None:
        self._fixed_date = fixed_date

    def today_for_organization(
        self,
        organization_id: UUID,
        timezone_name: str = "UTC",
    ) -> date:
        del organization_id, timezone_name
        return self._fixed_date


def authorize_policy_list_caller(
    caller: AuthenticatedCaller,
    required_permission: str = POLICY_LIST_PERMISSION,
) -> tuple[UUID, frozenset[str]]:
    """Validate identity status, role, explicit listing permission, organization, and scope."""
    if not caller.is_active:
        raise AccessDeniedException("Inactive callers are not permitted to list policies")

    if caller.role not in ALLOWED_POLICY_LIST_ROLES:
        raise AccessDeniedException("Caller role is not permitted to list policies")

    if required_permission not in caller.permissions:
        raise AccessDeniedException("Caller lacks required policy listing permission")

    if caller.organization_id is None:
        raise AccessDeniedException("Caller organization context is required")

    if not caller.authorized_scopes:
        raise AccessDeniedException("Caller has no authorized resource scopes")

    return caller.organization_id, caller.authorized_scopes


class ListPoliciesService:
    """Coordinates authorization, scope resolution, filtering, and response mapping."""

    def __init__(
        self,
        repository: PolicyRepositoryProtocol,
        clock: Optional[OrganizationClock] = None,
        required_permission: str = POLICY_LIST_PERMISSION,
    ) -> None:
        self._repository = repository
        self._clock: OrganizationClock = clock or SystemOrganizationClock()
        self._required_permission = required_permission

    @staticmethod
    def _to_summary_response(
        record: PolicyReadProjection,
        as_of_date: date,
    ) -> PolicySummaryResponse:
        effective_status = record.resolve_effective_status(as_of_date)
        return PolicySummaryResponse(
            policyId=record.policy_id,
            title=record.title,
            categoryId=record.category_id,
            versionNumber=record.version_number,
            publicationStatus=record.publication_status,
            effectiveStatus=effective_status,
            effectiveStartDate=record.effective_start_date,
            effectiveEndDate=record.effective_end_date,
            draftId=record.draft_id,
            versionId=record.version_id,
        )

    def list_policies(
        self,
        caller: AuthenticatedCaller,
        query: ListPoliciesQueryParams,
        request_id: str,
    ) -> ListPoliciesSuccessResponse:
        """Execute POL-API-002 read-only policy listing for an authorized management caller."""
        organization_id, authorized_scopes = authorize_policy_list_caller(
            caller=caller,
            required_permission=self._required_permission,
        )

        as_of_date = self._clock.today_for_organization(
            organization_id=organization_id,
            timezone_name=caller.timezone,
        )

        records, total = self._repository.list_policies(
            organization_id=organization_id,
            authorized_scopes=authorized_scopes,
            status=query.status,
            category_id=query.category_id,
            search_query=query.q,
            page=query.page,
            limit=query.limit,
            as_of_date=as_of_date,
        )

        items = [self._to_summary_response(record, as_of_date) for record in records]

        return ListPoliciesSuccessResponse(
            data=ListPoliciesDataResponse(items=items),
            meta=PaginationMetaResponse(
                page=query.page,
                limit=query.limit,
                total=total,
            ),
            requestId=request_id,
        )
