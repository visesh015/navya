# POL-API-002 List Policies — Application Execution Flow

## 1. Environment Setup

### 1.1 Repository & Tooling
- **Repository root**: `c:\employee-portal-` (existing modular monorepo structure preserved, including `backend/modules/Policies` casing and empty module placeholders).
- **Python virtual environment**: `.venv` created at the repository root using **Python 3.14.7**.
- **Python dependencies** (declared in `backend/pyproject.toml`, verified via `.venv\Scripts\python.exe -m pip check`):
  - `fastapi==0.165.2`
  - `uvicorn==0.55.0`
  - `pydantic==2.14.4` (with `pydantic_core==2.50.5`)
  - `opentelemetry-api==1.46.1` (installed automatically as a transitive dependency of `fastapi`)
- **Node.js & Vitest setup**:
  - Node.js `v24.21.0`, npm `11.19.0`
  - `vitest@3.2.4` installed as a `devDependency` in `package.json` and locked in `package-lock.json`
  - `vitest.config.js` sets `test.testTimeout = 15000` ms to accommodate cross-process Python bridge execution on Windows.

### 1.2 Environment Variables & Startup Command
Local mock authentication is strictly gated behind both environment variables:

```powershell
$env:APP_ENV = "local"
$env:EMP_ENABLE_MOCK_AUTH = "true"

.venv\Scripts\python.exe -m uvicorn integration.main:app --app-dir backend --host 127.0.0.1 --port 8000
```

---

## 2. Application Startup Flow

```mermaid
flowchart TD
    A[PowerShell Command] --> B[Virtual Environment Python]
    B --> C[Uvicorn ASGI Server]
    C --> D[backend/integration/main.py]
    D --> E[FastAPI Application Instance]
    E --> F[register_policies_exception_handlers]
    E --> G[backend/modules/Policies/main.py]
    G --> H[list_policies_controller.router]
```

1. Uvicorn loads `integration.main:app` with `--app-dir backend`.
2. `backend/integration/main.py` initializes `app = FastAPI(title="Employee Management Portal API")`.
3. `register_policies_exception_handlers(app)` from `backend/modules/Policies/exceptions.py` registers handlers for `PoliciesBaseException`, `RequestValidationError`, and unhandled `Exception`.
4. `app.include_router(policies_router)` mounts `backend/modules/Policies/main.py`, which includes `list_policies_router` from `backend/modules/Policies/controllers/list_policies_controller.py`.
5. `GET /health` is registered on `app` and `GET /api/v1/policies` is exposed in the OpenAPI schema.

---

## 3. Request and Response Execution Flow

```mermaid
flowchart TD
    A["GET /api/v1/policies"] --> B[FastAPI Router]
    B --> C["dependencies.py: get_current_caller"]
    C --> D["dependencies.py: get_authorized_policy_list_caller"]
    D --> E["list_policies_controller.py: list_policies"]
    E --> F["parse_list_policies_query -> ListPoliciesQueryParams"]
    F --> G["list_policies_service.py: ListPoliciesService.list_policies"]
    G --> H["list_policies_repository.py: InMemoryPolicyRepository.list_policies"]
    H --> I[Immutable PolicyReadProjection Store]
    I --> J[Org, Scope, Category, Search, Status Filtering]
    J --> K[Deterministic Sort and Offset/Limit Pagination]
    K --> L["(records, total)"]
    L --> M[PolicySummaryResponse Mapping]
    M --> N[ListPoliciesSuccessResponse]
    N --> O["build_list_policies_json_response"]
    O --> P["HTTP 200 JSON + X-Request-Id Header"]
```

### Step-by-Step Execution
1. **Routing**: FastAPI matches `GET /api/v1/policies` to `list_policies()` in `backend/modules/Policies/controllers/list_policies_controller.py`.
2. **Authentication (`backend/modules/Policies/dependencies.py`)**:
   - `get_current_caller` calls `resolve_mock_caller(authorization)`.
   - `is_mock_auth_enabled()` verifies `APP_ENV == "local"` and `EMP_ENABLE_MOCK_AUTH == "true"` (raises `DependencyUnavailableException` HTTP 503 `DEPENDENCY_UNAVAILABLE` otherwise).
   - `extract_bearer_token()` parses the `Bearer <token>` header (raises `UnauthenticatedException` HTTP 401 `UNAUTHENTICATED` if missing or malformed).
   - `MOCK_IDENTITIES_BY_TOKEN` resolves the predefined `AuthenticatedCaller` (raises `UnauthenticatedException` if unknown).
3. **Route Authorization (`dependencies.py` & `list_policies_service.py`)**:
   - `get_authorized_policy_list_caller` calls `authorize_policy_list_caller(caller)`.
   - Verifies `caller.is_active`, `caller.role in {HR, Admin, Super Admin}` (denying `Employee`), explicit permission `policies:policy:list` in `caller.permissions`, non-null `organization_id`, and non-empty `authorized_scopes`. Failures raise `AccessDeniedException` (HTTP 403 `ACCESS_DENIED`).
4. **Header, Body, and Query Validation (`list_policies_controller.py`)**:
   - `resolve_request_id(x_request_id)` validates `X-Request-Id` (1–128 nonblank chars, or generates `req_<hex>`), raising `InvalidHeaderException` (HTTP 400 `INVALID_HEADER`) if invalid.
   - `await request.body()` rejects non-empty GET bodies with `MalformedQueryException` (HTTP 400 `MALFORMED_QUERY`).
   - `parse_list_policies_query(raw_query_items)` rejects unknown or duplicate query keys with `InvalidQueryException` (HTTP 400 `INVALID_QUERY`), then validates `status`, `categoryId`, `q`, `page`, and `limit` using `ListPoliciesQueryParams.model_validate` (mapping Pydantic `ValidationError` to `PoliciesValidationException`, HTTP 422 `VALIDATION_ERROR`).
5. **Business Service (`backend/modules/Policies/services/list_policies_service.py`)**:
   - `get_list_policies_service` injects the `_DEFAULT_POLICY_REPOSITORY` singleton and `SystemOrganizationClock`.
   - `ListPoliciesService.list_policies(caller, query, request_id)` re-verifies `authorize_policy_list_caller(caller)`, resolves `as_of_date` via `self._clock.today_for_organization(...)`, invokes `self._repository.list_policies(...)`, maps each `PolicyReadProjection` to `PolicySummaryResponse` via `_to_summary_response()`, and builds `ListPoliciesSuccessResponse`.
6. **Repository (`backend/modules/Policies/repositories/list_policies_repository.py`)**:
   - `InMemoryPolicyRepository.list_policies(...)` reads `self._records` (a tuple of frozen `PolicyReadProjection` objects built by `build_default_mock_policies()`).
   - Filters strictly by `organization_id`, `resource_scope in authorized_scopes`, optional `category_id`, case-insensitive substring `q` in `title`, and `status` (`ALL`, `DRAFT`, `PUBLISHED`, `ACTIVE`, `UPCOMING`, `EXPIRED`) using `record.resolve_effective_status(as_of_date)`.
   - Sorts deterministically using `_sort_key`, computes `total = len(matching)` before pagination, and slices `matching[(page - 1) * limit : (page - 1) * limit + limit]`.
7. **Response Serialization (`list_policies_controller.py`)**:
   - `build_list_policies_json_response(result, request_id)` returns HTTP 200 `JSONResponse` with camelCase aliases (`model_dump(mode="json", by_alias=True)`) and the `X-Request-Id` response header.
8. **Error Handling (`backend/modules/Policies/exceptions.py`)**:
   - `policies_exception_handler`, `request_validation_exception_handler`, and `unhandled_exception_handler` convert exceptions into `build_error_envelope(...)` JSON responses (`{ "error": { "code", "message", "details" }, "requestId" }`) with `X-Request-Id` header and no stack trace leakage.

---

## 4. Unit Testing Execution Flow (Vitest + Python Bridge)

```mermaid
flowchart TD
    A["npm run test:unit:policies"] --> B[Vitest 3.2.4 Runner]
    B --> C["backend/tests/unit/policies/*.test.js"]
    C --> D["helpers/python_runner.js: runPythonUnit"]
    D --> E[".venv\\Scripts\\python.exe"]
    E --> F["helpers/python_unit_bridge.py"]
    F --> G[Production Python Units under modules.Policies]
    G --> H[JSON Result or Exception]
    H --> I[Vitest expect Assertions]
```

- **How it works**:
  1. Vitest executes the six test files under `backend/tests/unit/policies/`.
  2. Each test calls `runPythonUnit(action, payload)` in `python_runner.js`, which spawns `.venv\Scripts\python.exe` with `PYTHONPATH=backend` and `shell: false`, writing `{ action, payload }` to stdin.
  3. `python_unit_bridge.py` dispatches `action` to an `ACTION_HANDLERS` function that imports and invokes the real production Python classes/functions (`PolicyReadProjection`, `ListPoliciesQueryParams`, `PolicySummaryResponse`, `InMemoryPolicyRepository`, `ListPoliciesService`, `is_mock_auth_enabled`, `resolve_mock_caller`, `authorize_policy_list_caller`, `resolve_request_id`, `build_error_envelope`, `parse_list_policies_query`, `list_policies`).
  4. Isolation uses Python standard library `unittest.mock.MagicMock` (for repository and service doubles) and `unittest.mock.patch.dict(os.environ, ..., clear=True)` (for environment gating without mutating host variables).
  5. Expected domain/validation exceptions (`PoliciesBaseException`, `ValidationError`, `ValueError`) serialize as `{ "ok": false, "exception": ... }`. Unexpected Python crashes serialize with `"unexpected": true` and fail the Vitest test immediately.
- **Scope distinction**: These are direct function-level and unit-level tests. No HTTP requests, FastAPI `TestClient`, Uvicorn requests, or Postman/integration/E2E tests were executed; FastAPI ASGI routing and HTTP header/body transport parsing remain subject to future API integration testing.

---

## 5. Unavailable Reference Sources and Provisional Assumptions

The following external reference documents listed in the task brief were **not present** in the repository workspace:
1. `EMP-Policies-API.zip` (POL-API-014 reference implementation)
2. Policies API Design v1.2 — POL-API-002 worksheet
3. Policies requirements document
4. Policies workflow design
5. Policies data objects and relationships

All business behavior was therefore derived strictly from the POL-API-002 specification in the task brief and the repository's existing architectural READMEs, with the following **provisional assumptions** requiring team confirmation:
1. **Listing permission identifier**: `POLICY_LIST_PERMISSION = "policies:policy:list"` is a provisional local mock permission identifier pending canonical RBAC registry confirmation.
2. **Effective date boundary semantics**: `compute_effective_status()` treats `effective_start_date` and `effective_end_date` as inclusive (`effective_start_date <= as_of_date <= effective_end_date` -> `ACTIVE`; `as_of_date < effective_start_date` -> `UPCOMING`; `as_of_date > effective_end_date` -> `EXPIRED`).
3. **Deterministic ordering**: Pending Section H specification, `InMemoryPolicyRepository` sorts by `(title.lower(), version_number, str(policy_id), str(version_id or draft_id))` ascending.
4. **Multi-version projection representation**: `PolicyReadProjection` exposes both active/historical/upcoming published versions and draft revisions as discrete list projection rows rather than collapsing to a single revision per `policy_id`.
5. **Organization timezone fallback**: Because `tzdata` is not installed in the Windows Python 3.14 virtual environment, `SystemOrganizationClock` falls back to `datetime.now(timezone.utc).date()` when `ZoneInfo` cannot resolve a zone key; production integration must supply `tzdata` and organization timezone metadata.
6. **Deferred production integrations**: PostgreSQL/SQLAlchemy persistence (`PolicyRepositoryProtocol` replacement), Firebase/JWT verification (`backend/shared/security`), shared error/response envelopes (`backend/shared/schemas`), and category-level RBAC lookups are deferred outside this local endpoint scope.
