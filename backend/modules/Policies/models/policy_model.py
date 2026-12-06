"""Domain models and read projections for the Policies module (POL-API-002)."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from enum import Enum
from typing import Optional
from uuid import UUID


class PublicationStatus(str, Enum):
    """Publication lifecycle state of a policy revision."""

    DRAFT = "DRAFT"
    PUBLISHED = "PUBLISHED"


class EffectiveStatus(str, Enum):
    """Effective date lifecycle state of a published policy version."""

    ACTIVE = "ACTIVE"
    UPCOMING = "UPCOMING"
    EXPIRED = "EXPIRED"


class PolicyListStatusFilter(str, Enum):
    """Supported status query filter values for POL-API-002."""

    ALL = "ALL"
    DRAFT = "DRAFT"
    PUBLISHED = "PUBLISHED"
    ACTIVE = "ACTIVE"
    UPCOMING = "UPCOMING"
    EXPIRED = "EXPIRED"


class CallerRole(str, Enum):
    """Supported caller roles in the Employee Management Portal."""

    EMPLOYEE = "Employee"
    HR = "HR"
    ADMIN = "Admin"
    SUPER_ADMIN = "Super Admin"


@dataclass(frozen=True)
class AuthenticatedCaller:
    """Authenticated caller security context resolved from auth dependencies."""

    user_id: UUID
    organization_id: Optional[UUID]
    role: CallerRole
    permissions: frozenset[str] = field(default_factory=frozenset)
    authorized_scopes: frozenset[str] = field(default_factory=frozenset)
    is_active: bool = True
    timezone: str = "UTC"


@dataclass(frozen=True)
class PolicyCategory:
    """Reusable domain entity representing a policy category (table: policy_categories)."""

    category_id: UUID
    organization_id: UUID
    name: str
    is_active: bool = True


@dataclass(frozen=True)
class Policy:
    """Reusable domain entity representing a policy header (table: policies)."""

    policy_id: UUID
    organization_id: UUID
    category_id: UUID
    title: str
    resource_scope: str


@dataclass(frozen=True)
class PolicyRevision:
    """Reusable domain entity representing a policy revision (table: policy_revisions)."""

    revision_id: UUID
    policy_id: UUID
    version_number: int
    publication_status: PublicationStatus
    effective_start_date: Optional[date] = None
    effective_end_date: Optional[date] = None
    draft_id: Optional[UUID] = None
    version_id: Optional[UUID] = None


@dataclass(frozen=True)
class PolicyVersion:
    """Reusable domain entity representing a published policy version (table: policy_versions)."""

    version_id: UUID
    policy_id: UUID
    revision_id: UUID
    version_number: int
    effective_start_date: date
    effective_end_date: Optional[date] = None


def compute_effective_status(
    publication_status: PublicationStatus,
    effective_start_date: Optional[date],
    effective_end_date: Optional[date],
    as_of_date: date,
) -> Optional[EffectiveStatus]:
    """Compute effective status using inclusive start and end date boundaries.

    Provisional boundary rule (pending Policies API Design v1.2 Section H verification):
    - DRAFT records always have effective_status = None.
    - PUBLISHED records are UPCOMING when as_of_date < effective_start_date.
    - PUBLISHED records are EXPIRED when effective_end_date is set and as_of_date > effective_end_date.
    - Otherwise PUBLISHED records are ACTIVE.
    """
    if publication_status == PublicationStatus.DRAFT:
        return None
    if effective_start_date is None:
        raise ValueError("Published policy must have an effective_start_date.")
    if as_of_date < effective_start_date:
        return EffectiveStatus.UPCOMING
    if effective_end_date is not None and as_of_date > effective_end_date:
        return EffectiveStatus.EXPIRED
    return EffectiveStatus.ACTIVE


@dataclass(frozen=True)
class PolicyReadProjection:
    """Mock read projection for POL-API-002 List Policies.

    This immutable projection represents the joined read view across policies,
    policy_categories, policy_revisions, and policy_versions without creating
    physical SQLAlchemy or PostgreSQL tables.
    """

    policy_id: UUID
    organization_id: UUID
    title: str
    category_id: UUID
    version_number: int
    publication_status: PublicationStatus
    resource_scope: str
    effective_start_date: Optional[date] = None
    effective_end_date: Optional[date] = None
    draft_id: Optional[UUID] = None
    version_id: Optional[UUID] = None

    def __post_init__(self) -> None:
        if not self.title or not self.title.strip():
            raise ValueError("Policy title must be nonblank.")
        if not self.resource_scope or not self.resource_scope.strip():
            raise ValueError("Resource scope must be nonblank.")
        if self.version_number < 1:
            raise ValueError("Version number must be at least 1.")

        if self.publication_status == PublicationStatus.DRAFT:
            if self.draft_id is None:
                raise ValueError("Draft policy projection must define draft_id.")
            if self.version_id is not None:
                raise ValueError("Draft policy projection must not define version_id.")
        elif self.publication_status == PublicationStatus.PUBLISHED:
            if self.version_id is None:
                raise ValueError("Published policy projection must define version_id.")
            if self.draft_id is not None:
                raise ValueError("Published policy projection must not define draft_id.")
            if self.effective_start_date is None:
                raise ValueError("Published policy projection must define effective_start_date.")

        if (
            self.effective_start_date is not None
            and self.effective_end_date is not None
            and self.effective_end_date < self.effective_start_date
        ):
            raise ValueError("effective_end_date cannot be earlier than effective_start_date.")

    def resolve_effective_status(self, as_of_date: date) -> Optional[EffectiveStatus]:
        """Return computed effective status for this projection at as_of_date."""
        return compute_effective_status(
            publication_status=self.publication_status,
            effective_start_date=self.effective_start_date,
            effective_end_date=self.effective_end_date,
            as_of_date=as_of_date,
        )
