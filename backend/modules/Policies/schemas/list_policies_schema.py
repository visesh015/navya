"""Pydantic request and response schemas for POL-API-002 List Policies."""

from __future__ import annotations

import re
from datetime import date
from typing import Any, Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from modules.Policies.models.policy_model import (
    EffectiveStatus,
    PolicyListStatusFilter,
    PublicationStatus,
)

_INTEGER_STR_PATTERN = re.compile(r"^[+-]?\d+$")
_UUID_STR_PATTERN = re.compile(
    r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$"
)


def _parse_query_int(value: Any, field_name: str) -> int:
    """Explicitly convert HTTP query strings or ints to int while rejecting bool/float/malformed strings."""
    if isinstance(value, bool) or isinstance(value, float):
        raise ValueError(f"{field_name} must be a valid integer")
    if isinstance(value, int):
        return value
    if isinstance(value, str):
        stripped = value.strip()
        if not stripped or not _INTEGER_STR_PATTERN.match(stripped):
            raise ValueError(f"{field_name} must be a valid integer")
        return int(stripped)
    raise ValueError(f"{field_name} must be a valid integer")


class ListPoliciesQueryParams(BaseModel):
    """Validated query parameters for GET /api/v1/policies."""

    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    status: PolicyListStatusFilter = Field(default=PolicyListStatusFilter.ALL)
    category_id: Optional[UUID] = Field(default=None, alias="categoryId")
    q: Optional[str] = Field(default=None)
    page: int = Field(default=1, ge=1)
    limit: int = Field(default=20, ge=1, le=100)

    @field_validator("status", mode="before")
    @classmethod
    def validate_status(cls, value: Any) -> Any:
        if value is None:
            return PolicyListStatusFilter.ALL
        if isinstance(value, PolicyListStatusFilter):
            return value
        if isinstance(value, str):
            stripped = value.strip()
            if not stripped:
                raise ValueError("status must not be blank")
            return PolicyListStatusFilter(stripped)
        raise ValueError("status must be a valid status value")

    @field_validator("category_id", mode="before")
    @classmethod
    def validate_category_id(cls, value: Any) -> Any:
        if value is None:
            return None
        if isinstance(value, UUID):
            return value
        if isinstance(value, str):
            stripped = value.strip()
            if not _UUID_STR_PATTERN.match(stripped):
                raise ValueError("categoryId must be a valid UUID")
            return UUID(stripped)
        raise ValueError("categoryId must be a valid UUID")

    @field_validator("q", mode="before")
    @classmethod
    def validate_q(cls, value: Any) -> Optional[str]:
        if value is None:
            return None
        if not isinstance(value, str):
            raise ValueError("q must be a string")
        if len(value) > 200:
            raise ValueError("q must be at most 200 characters")
        stripped = value.strip()
        if not stripped:
            raise ValueError("q must be 1 to 200 nonblank characters")
        return stripped

    @field_validator("page", mode="before")
    @classmethod
    def validate_page(cls, value: Any) -> int:
        if value is None:
            return 1
        return _parse_query_int(value, "page")

    @field_validator("limit", mode="before")
    @classmethod
    def validate_limit(cls, value: Any) -> int:
        if value is None:
            return 20
        return _parse_query_int(value, "limit")


class PolicySummaryResponse(BaseModel):
    """Contract representation of a single policy item in POL-API-002."""

    model_config = ConfigDict(populate_by_name=True)

    policy_id: UUID = Field(alias="policyId")
    title: str
    category_id: UUID = Field(alias="categoryId")
    version_number: int = Field(alias="versionNumber", ge=1)
    publication_status: PublicationStatus = Field(alias="publicationStatus")
    effective_status: Optional[EffectiveStatus] = Field(default=None, alias="effectiveStatus")
    effective_start_date: Optional[date] = Field(default=None, alias="effectiveStartDate")
    effective_end_date: Optional[date] = Field(default=None, alias="effectiveEndDate")
    draft_id: Optional[UUID] = Field(default=None, alias="draftId")
    version_id: Optional[UUID] = Field(default=None, alias="versionId")

    @model_validator(mode="after")
    def validate_lifecycle_consistency(self) -> "PolicySummaryResponse":
        if self.publication_status == PublicationStatus.DRAFT:
            if self.effective_status is not None:
                raise ValueError("DRAFT policy summary must have effectiveStatus=null")
            if self.draft_id is None:
                raise ValueError("DRAFT policy summary must include draftId")
            if self.version_id is not None:
                raise ValueError("DRAFT policy summary must have versionId=null")
        elif self.publication_status == PublicationStatus.PUBLISHED:
            if self.effective_status is None:
                raise ValueError("PUBLISHED policy summary must include effectiveStatus")
            if self.draft_id is not None:
                raise ValueError("PUBLISHED policy summary must have draftId=null")
            if self.version_id is None:
                raise ValueError("PUBLISHED policy summary must include versionId")

        if (
            self.effective_start_date is not None
            and self.effective_end_date is not None
            and self.effective_end_date < self.effective_start_date
        ):
            raise ValueError("effectiveEndDate cannot be earlier than effectiveStartDate")

        return self


class ListPoliciesDataResponse(BaseModel):
    """Data payload wrapper containing policy summary items."""

    items: list[PolicySummaryResponse]


class PaginationMetaResponse(BaseModel):
    """Pagination metadata returned by POL-API-002."""

    page: int = Field(ge=1)
    limit: int = Field(ge=1, le=100)
    total: int = Field(ge=0)


class ListPoliciesSuccessResponse(BaseModel):
    """Standard success envelope for POL-API-002."""

    model_config = ConfigDict(populate_by_name=True)

    data: ListPoliciesDataResponse
    meta: PaginationMetaResponse
    request_id: str = Field(alias="requestId")


class ErrorDetailSchema(BaseModel):
    """Single validation or request error detail."""

    field: str
    issue: str


class ErrorBodySchema(BaseModel):
    """Standard error object inside ErrorEnvelopeSchema."""

    code: str
    message: str
    details: list[ErrorDetailSchema] = Field(default_factory=list)


class ErrorEnvelopeSchema(BaseModel):
    """Standard error response envelope for POL-API-002."""

    model_config = ConfigDict(populate_by_name=True)

    error: ErrorBodySchema
    request_id: str = Field(alias="requestId")
