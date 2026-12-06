"""Repository protocol and in-memory mock repository for POL-API-002."""

from __future__ import annotations

from datetime import date
from typing import Optional, Protocol, Sequence
from uuid import UUID

from modules.Policies.models.policy_model import (
    EffectiveStatus,
    PolicyListStatusFilter,
    PolicyReadProjection,
    PublicationStatus,
)

# Deterministic organization and category UUIDs for local mock data and tests.
ORG_ALPHA_ID = UUID("11111111-1111-4111-8111-111111111111")
ORG_BETA_ID = UUID("22222222-2222-4222-8222-222222222222")

CAT_SECURITY_ID = UUID("9d90a666-5388-5b51-ac45-cbe6de0bb020")
CAT_LEAVE_ID = UUID("33333333-3333-4333-8333-333333333331")
CAT_WORKPLACE_ID = UUID("33333333-3333-4333-8333-333333333332")
CAT_BETA_GENERAL_ID = UUID("44444444-4444-4444-8444-444444444441")

SCOPE_GENERAL = "GENERAL"
SCOPE_HR_POLICIES = "HR_POLICIES"
SCOPE_EXECUTIVE_RESTRICTED = "EXECUTIVE_RESTRICTED"


def build_default_mock_policies() -> tuple[PolicyReadProjection, ...]:
    """Build deterministic mock policy read projections across orgs, categories, and lifecycles."""
    return (
        # Org Alpha — Active published policy (Information Security)
        PolicyReadProjection(
            policy_id=UUID("a375e278-d874-5625-8aea-7aae08aa3cc8"),
            organization_id=ORG_ALPHA_ID,
            title="Information Security Policy",
            category_id=CAT_SECURITY_ID,
            version_number=1,
            publication_status=PublicationStatus.PUBLISHED,
            effective_start_date=date(2026, 11, 1),
            effective_end_date=None,
            draft_id=None,
            version_id=UUID("5e5830e3-117e-50d3-8a26-5f14d838debd"),
            resource_scope=SCOPE_GENERAL,
        ),
        # Org Alpha — Multiple versions of Annual Leave Policy (v1 expired, v2 active)
        PolicyReadProjection(
            policy_id=UUID("aaaaaaaa-0001-4000-8000-000000000001"),
            organization_id=ORG_ALPHA_ID,
            title="Annual Leave Policy",
            category_id=CAT_LEAVE_ID,
            version_number=1,
            publication_status=PublicationStatus.PUBLISHED,
            effective_start_date=date(2025, 1, 1),
            effective_end_date=date(2025, 12, 31),
            draft_id=None,
            version_id=UUID("bbbbbbbb-0001-4000-8000-000000000001"),
            resource_scope=SCOPE_HR_POLICIES,
        ),
        PolicyReadProjection(
            policy_id=UUID("aaaaaaaa-0001-4000-8000-000000000001"),
            organization_id=ORG_ALPHA_ID,
            title="Annual Leave Policy",
            category_id=CAT_LEAVE_ID,
            version_number=2,
            publication_status=PublicationStatus.PUBLISHED,
            effective_start_date=date(2026, 1, 1),
            effective_end_date=date(2026, 12, 31),
            draft_id=None,
            version_id=UUID("bbbbbbbb-0001-4000-8000-000000000002"),
            resource_scope=SCOPE_HR_POLICIES,
        ),
        # Org Alpha — Upcoming published policy
        PolicyReadProjection(
            policy_id=UUID("aaaaaaaa-0002-4000-8000-000000000002"),
            organization_id=ORG_ALPHA_ID,
            title="Parental Leave Policy",
            category_id=CAT_LEAVE_ID,
            version_number=1,
            publication_status=PublicationStatus.PUBLISHED,
            effective_start_date=date(2027, 1, 1),
            effective_end_date=None,
            draft_id=None,
            version_id=UUID("bbbbbbbb-0002-4000-8000-000000000001"),
            resource_scope=SCOPE_HR_POLICIES,
        ),
        # Org Alpha — Draft policy (similar title containing "Leave")
        PolicyReadProjection(
            policy_id=UUID("aaaaaaaa-0003-4000-8000-000000000003"),
            organization_id=ORG_ALPHA_ID,
            title="Remote Work and Leave Guidelines",
            category_id=CAT_WORKPLACE_ID,
            version_number=1,
            publication_status=PublicationStatus.DRAFT,
            effective_start_date=None,
            effective_end_date=None,
            draft_id=UUID("cccccccc-0003-4000-8000-000000000001"),
            version_id=None,
            resource_scope=SCOPE_GENERAL,
        ),
        # Org Alpha — Active v1 + Draft v2 for Code of Conduct
        PolicyReadProjection(
            policy_id=UUID("aaaaaaaa-0004-4000-8000-000000000004"),
            organization_id=ORG_ALPHA_ID,
            title="Code of Conduct",
            category_id=CAT_WORKPLACE_ID,
            version_number=1,
            publication_status=PublicationStatus.PUBLISHED,
            effective_start_date=date(2026, 3, 1),
            effective_end_date=None,
            draft_id=None,
            version_id=UUID("bbbbbbbb-0004-4000-8000-000000000001"),
            resource_scope=SCOPE_GENERAL,
        ),
        PolicyReadProjection(
            policy_id=UUID("aaaaaaaa-0004-4000-8000-000000000004"),
            organization_id=ORG_ALPHA_ID,
            title="Code of Conduct",
            category_id=CAT_WORKPLACE_ID,
            version_number=2,
            publication_status=PublicationStatus.DRAFT,
            effective_start_date=date(2027, 2, 1),
            effective_end_date=None,
            draft_id=UUID("cccccccc-0004-4000-8000-000000000002"),
            version_id=None,
            resource_scope=SCOPE_GENERAL,
        ),
        # Org Alpha — Expired historical policy
        PolicyReadProjection(
            policy_id=UUID("aaaaaaaa-0005-4000-8000-000000000005"),
            organization_id=ORG_ALPHA_ID,
            title="Legacy Travel Policy",
            category_id=CAT_WORKPLACE_ID,
            version_number=1,
            publication_status=PublicationStatus.PUBLISHED,
            effective_start_date=date(2024, 1, 1),
            effective_end_date=date(2025, 6, 30),
            draft_id=None,
            version_id=UUID("bbbbbbbb-0005-4000-8000-000000000001"),
            resource_scope=SCOPE_GENERAL,
        ),
        # Org Alpha — Restricted resource scope (not visible to standard HR without executive scope)
        PolicyReadProjection(
            policy_id=UUID("aaaaaaaa-0006-4000-8000-000000000006"),
            organization_id=ORG_ALPHA_ID,
            title="Executive Compensation Policy",
            category_id=CAT_SECURITY_ID,
            version_number=1,
            publication_status=PublicationStatus.PUBLISHED,
            effective_start_date=date(2026, 1, 1),
            effective_end_date=None,
            draft_id=None,
            version_id=UUID("bbbbbbbb-0006-4000-8000-000000000001"),
            resource_scope=SCOPE_EXECUTIVE_RESTRICTED,
        ),
        # Org Beta — Separate organization records for tenant isolation
        PolicyReadProjection(
            policy_id=UUID("dddddddd-0001-4000-8000-000000000001"),
            organization_id=ORG_BETA_ID,
            title="Beta Leave Policy",
            category_id=CAT_BETA_GENERAL_ID,
            version_number=1,
            publication_status=PublicationStatus.PUBLISHED,
            effective_start_date=date(2026, 5, 1),
            effective_end_date=None,
            draft_id=None,
            version_id=UUID("eeeeeeee-0001-4000-8000-000000000001"),
            resource_scope=SCOPE_HR_POLICIES,
        ),
        PolicyReadProjection(
            policy_id=UUID("dddddddd-0002-4000-8000-000000000002"),
            organization_id=ORG_BETA_ID,
            title="Beta Security Draft",
            category_id=CAT_BETA_GENERAL_ID,
            version_number=1,
            publication_status=PublicationStatus.DRAFT,
            effective_start_date=None,
            effective_end_date=None,
            draft_id=UUID("ffffffff-0002-4000-8000-000000000001"),
            version_id=None,
            resource_scope=SCOPE_GENERAL,
        ),
    )


class PolicyRepositoryProtocol(Protocol):
    """Repository abstraction enabling seamless replacement with PostgreSQL/SQLAlchemy."""

    def list_policies(
        self,
        *,
        organization_id: UUID,
        authorized_scopes: frozenset[str],
        status: PolicyListStatusFilter,
        category_id: Optional[UUID],
        search_query: Optional[str],
        page: int,
        limit: int,
        as_of_date: date,
    ) -> tuple[list[PolicyReadProjection], int]:
        """Return paginated matching policy projections and total matching count."""


class InMemoryPolicyRepository:
    """In-memory deterministic repository implementation for local development and unit tests."""

    def __init__(self, records: Optional[Sequence[PolicyReadProjection]] = None) -> None:
        if records is None:
            self._records: tuple[PolicyReadProjection, ...] = build_default_mock_policies()
        else:
            self._records = tuple(records)

    @property
    def records(self) -> tuple[PolicyReadProjection, ...]:
        """Return immutable snapshot of stored records."""
        return self._records

    @staticmethod
    def _matches_status(
        record: PolicyReadProjection,
        status: PolicyListStatusFilter,
        as_of_date: date,
    ) -> bool:
        if status == PolicyListStatusFilter.ALL:
            return True
        if status == PolicyListStatusFilter.DRAFT:
            return record.publication_status == PublicationStatus.DRAFT
        if status == PolicyListStatusFilter.PUBLISHED:
            return record.publication_status == PublicationStatus.PUBLISHED
        if record.publication_status != PublicationStatus.PUBLISHED:
            return False
        effective = record.resolve_effective_status(as_of_date)
        if status == PolicyListStatusFilter.ACTIVE:
            return effective == EffectiveStatus.ACTIVE
        if status == PolicyListStatusFilter.UPCOMING:
            return effective == EffectiveStatus.UPCOMING
        if status == PolicyListStatusFilter.EXPIRED:
            return effective == EffectiveStatus.EXPIRED
        return False

    @staticmethod
    def _sort_key(record: PolicyReadProjection) -> tuple[str, int, str, str]:
        """Provisional deterministic ordering: title asc, version asc, policyId asc, revision tie-breaker."""
        revision_tie = str(record.version_id or record.draft_id)
        return (
            record.title.lower(),
            record.version_number,
            str(record.policy_id),
            revision_tie,
        )

    def list_policies(
        self,
        *,
        organization_id: UUID,
        authorized_scopes: frozenset[str],
        status: PolicyListStatusFilter,
        category_id: Optional[UUID],
        search_query: Optional[str],
        page: int,
        limit: int,
        as_of_date: date,
    ) -> tuple[list[PolicyReadProjection], int]:
        """Filter by org, resource scope, category, title search, status, sort, and paginate."""
        search_lower = search_query.lower() if search_query is not None else None

        matching: list[PolicyReadProjection] = []
        for record in self._records:
            if record.organization_id != organization_id:
                continue
            if record.resource_scope not in authorized_scopes:
                continue
            if category_id is not None and record.category_id != category_id:
                continue
            if search_lower is not None and search_lower not in record.title.lower():
                continue
            if not self._matches_status(record, status, as_of_date):
                continue
            matching.append(record)

        matching.sort(key=self._sort_key)

        total = len(matching)
        offset = (page - 1) * limit
        paged_items = list(matching[offset : offset + limit])
        return paged_items, total
