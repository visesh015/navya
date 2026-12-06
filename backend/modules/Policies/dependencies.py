"""FastAPI dependencies and local mock authentication for the Policies module."""

from __future__ import annotations

import os
from typing import Mapping, Optional
from uuid import UUID

from fastapi import Depends, Header

from modules.Policies.exceptions import (
    DependencyUnavailableException,
    UnauthenticatedException,
)
from modules.Policies.models.policy_model import AuthenticatedCaller, CallerRole
from modules.Policies.repositories.list_policies_repository import (
    ORG_ALPHA_ID,
    ORG_BETA_ID,
    SCOPE_EXECUTIVE_RESTRICTED,
    SCOPE_GENERAL,
    SCOPE_HR_POLICIES,
    InMemoryPolicyRepository,
    PolicyRepositoryProtocol,
)
from modules.Policies.services.list_policies_service import (
    POLICY_LIST_PERMISSION,
    ListPoliciesService,
    OrganizationClock,
    SystemOrganizationClock,
    authorize_policy_list_caller,
)

# Deterministic local mock bearer tokens mapped to fixed caller identities.
MOCK_IDENTITIES_BY_TOKEN: dict[str, AuthenticatedCaller] = {
    "mock-hr-authorized": AuthenticatedCaller(
        user_id=UUID("90000001-0000-4000-8000-000000000001"),
        organization_id=ORG_ALPHA_ID,
        role=CallerRole.HR,
        permissions=frozenset({POLICY_LIST_PERMISSION}),
        authorized_scopes=frozenset({SCOPE_GENERAL, SCOPE_HR_POLICIES}),
        is_active=True,
    ),
    "mock-hr-no-permission": AuthenticatedCaller(
        user_id=UUID("90000001-0000-4000-8000-000000000002"),
        organization_id=ORG_ALPHA_ID,
        role=CallerRole.HR,
        permissions=frozenset(),
        authorized_scopes=frozenset({SCOPE_GENERAL, SCOPE_HR_POLICIES}),
        is_active=True,
    ),
    "mock-admin-authorized": AuthenticatedCaller(
        user_id=UUID("90000001-0000-4000-8000-000000000003"),
        organization_id=ORG_ALPHA_ID,
        role=CallerRole.ADMIN,
        permissions=frozenset({POLICY_LIST_PERMISSION}),
        authorized_scopes=frozenset(
            {SCOPE_GENERAL, SCOPE_HR_POLICIES, SCOPE_EXECUTIVE_RESTRICTED}
        ),
        is_active=True,
    ),
    "mock-admin-no-permission": AuthenticatedCaller(
        user_id=UUID("90000001-0000-4000-8000-000000000004"),
        organization_id=ORG_ALPHA_ID,
        role=CallerRole.ADMIN,
        permissions=frozenset(),
        authorized_scopes=frozenset({SCOPE_GENERAL, SCOPE_HR_POLICIES}),
        is_active=True,
    ),
    "mock-super-admin-authorized": AuthenticatedCaller(
        user_id=UUID("90000001-0000-4000-8000-000000000005"),
        organization_id=ORG_ALPHA_ID,
        role=CallerRole.SUPER_ADMIN,
        permissions=frozenset({POLICY_LIST_PERMISSION}),
        authorized_scopes=frozenset(
            {SCOPE_GENERAL, SCOPE_HR_POLICIES, SCOPE_EXECUTIVE_RESTRICTED}
        ),
        is_active=True,
    ),
    "mock-super-admin-no-permission": AuthenticatedCaller(
        user_id=UUID("90000001-0000-4000-8000-000000000006"),
        organization_id=ORG_ALPHA_ID,
        role=CallerRole.SUPER_ADMIN,
        permissions=frozenset(),
        authorized_scopes=frozenset({SCOPE_GENERAL, SCOPE_HR_POLICIES}),
        is_active=True,
    ),
    "mock-employee": AuthenticatedCaller(
        user_id=UUID("90000001-0000-4000-8000-000000000007"),
        organization_id=ORG_ALPHA_ID,
        role=CallerRole.EMPLOYEE,
        permissions=frozenset(),
        authorized_scopes=frozenset({SCOPE_GENERAL}),
        is_active=True,
    ),
    "mock-inactive-caller": AuthenticatedCaller(
        user_id=UUID("90000001-0000-4000-8000-000000000008"),
        organization_id=ORG_ALPHA_ID,
        role=CallerRole.HR,
        permissions=frozenset({POLICY_LIST_PERMISSION}),
        authorized_scopes=frozenset({SCOPE_GENERAL, SCOPE_HR_POLICIES}),
        is_active=False,
    ),
    "mock-hr-other-org": AuthenticatedCaller(
        user_id=UUID("90000001-0000-4000-8000-000000000009"),
        organization_id=ORG_BETA_ID,
        role=CallerRole.HR,
        permissions=frozenset({POLICY_LIST_PERMISSION}),
        authorized_scopes=frozenset({SCOPE_GENERAL, SCOPE_HR_POLICIES}),
        is_active=True,
    ),
}

_DEFAULT_POLICY_REPOSITORY = InMemoryPolicyRepository()


def is_mock_auth_enabled(env: Optional[Mapping[str, str]] = None) -> bool:
    """Return True only when APP_ENV=local and EMP_ENABLE_MOCK_AUTH=true."""
    source = os.environ if env is None else env
    app_env = source.get("APP_ENV", "").strip().lower()
    enable_mock = source.get("EMP_ENABLE_MOCK_AUTH", "").strip().lower()
    return app_env == "local" and enable_mock == "true"


def extract_bearer_token(authorization: Optional[str]) -> str:
    """Extract and validate the Bearer token from an Authorization header."""
    if authorization is None or not authorization.strip():
        raise UnauthenticatedException("Authorization header is required")

    parts = authorization.strip().split(" ", 1)
    if len(parts) != 2 or parts[0].lower() != "bearer":
        raise UnauthenticatedException("Authorization header must use Bearer scheme")

    token = parts[1].strip()
    if not token or " " in token:
        raise UnauthenticatedException("Malformed Bearer token")

    return token


def resolve_mock_caller(
    authorization: Optional[str],
    env: Optional[Mapping[str, str]] = None,
) -> AuthenticatedCaller:
    """Resolve an authenticated caller from predefined local mock identities."""
    if not is_mock_auth_enabled(env=env):
        raise DependencyUnavailableException(
            "Local mock authentication is disabled for the current environment"
        )

    token = extract_bearer_token(authorization)
    caller = MOCK_IDENTITIES_BY_TOKEN.get(token)
    if caller is None:
        raise UnauthenticatedException("Invalid or unrecognized authentication token")

    return caller


def get_current_caller(
    authorization: Optional[str] = Header(default=None, alias="Authorization"),
) -> AuthenticatedCaller:
    """FastAPI dependency resolving the authenticated caller."""
    return resolve_mock_caller(authorization=authorization)


def get_authorized_policy_list_caller(
    caller: AuthenticatedCaller = Depends(get_current_caller),
) -> AuthenticatedCaller:
    """FastAPI dependency enforcing POL-API-002 management listing authorization."""
    authorize_policy_list_caller(caller)
    return caller


def get_policy_repository() -> PolicyRepositoryProtocol:
    """Provide the shared local InMemoryPolicyRepository singleton."""
    return _DEFAULT_POLICY_REPOSITORY


def get_organization_clock() -> OrganizationClock:
    """Provide the organization-local date clock."""
    return SystemOrganizationClock()


def get_list_policies_service(
    repository: PolicyRepositoryProtocol = Depends(get_policy_repository),
    clock: OrganizationClock = Depends(get_organization_clock),
) -> ListPoliciesService:
    """Construct ListPoliciesService via dependency injection."""
    return ListPoliciesService(repository=repository, clock=clock)
