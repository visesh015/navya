import { describe, expect, it } from "vitest";
import { runPythonUnit } from "./helpers/python_runner.js";

const ORG_ALPHA_ID = "11111111-1111-4111-8111-111111111111";
const CAT_SECURITY_ID = "9d90a666-5388-5b51-ac45-cbe6de0bb020";
const POLICY_ID = "a375e278-d874-5625-8aea-7aae08aa3cc8";
const VERSION_ID = "5e5830e3-117e-50d3-8a26-5f14d838debd";
const DRAFT_ID = "cccccccc-0003-4000-8000-000000000001";
const PERMISSION = "policies:policy:list";

function makeCaller(overrides = {}) {
  return {
    userId: "90000001-0000-4000-8000-000000000001",
    organizationId: ORG_ALPHA_ID,
    role: "HR",
    permissions: [PERMISSION],
    authorizedScopes: ["GENERAL", "HR_POLICIES"],
    isActive: true,
    timezone: "UTC",
    ...overrides,
  };
}

describe("ListPoliciesService", () => {
  describe("authorization", () => {
    it.each([
      { role: "HR", name: "Authorized HR" },
      { role: "Admin", name: "Authorized Admin" },
      { role: "Super Admin", name: "Authorized Super Admin" },
    ])("allows $name with explicit listing permission", async ({ role }) => {
      const res = await runPythonUnit("service.list_with_mock_repo", {
        caller: makeCaller({ role }),
        asOfDate: "2026-12-06",
        query: {},
        repoReturnItems: [],
        repoReturnTotal: 0,
      });

      expect(res.ok).toBe(true);
      expect(res.result.repoCalled).toBe(true);
      expect(res.result.response.meta).toEqual({ page: 1, limit: 20, total: 0 });
    });

    it.each([
      {
        name: "Employee role",
        overrides: { role: "Employee", permissions: [] },
      },
      {
        name: "HR without listing permission",
        overrides: { role: "HR", permissions: [] },
      },
      {
        name: "Admin without listing permission",
        overrides: { role: "Admin", permissions: [] },
      },
      {
        name: "Super Admin without listing permission",
        overrides: { role: "Super Admin", permissions: [] },
      },
      {
        name: "Inactive caller",
        overrides: { isActive: false },
      },
      {
        name: "Missing organization",
        overrides: { organizationId: null },
      },
      {
        name: "Empty authorized resource scopes",
        overrides: { authorizedScopes: [] },
      },
    ])("denies $name and never invokes repository", async ({ overrides }) => {
      const res = await runPythonUnit("service.list_with_mock_repo", {
        caller: makeCaller(overrides),
        asOfDate: "2026-12-06",
        query: {},
      });

      expect(res.ok).toBe(false);
      expect(res.repoCalled).toBe(false);
      expect(res.exception.statusCode).toBe(403);
      expect(res.exception.code).toBe("ACCESS_DENIED");
    });
  });

  describe("business behavior and repository coordination", () => {
    it("forwards caller org, scopes, filters, pagination, and injected clock date to repository", async () => {
      const res = await runPythonUnit("service.list_with_mock_repo", {
        caller: makeCaller({
          authorizedScopes: ["HR_POLICIES", "GENERAL"],
        }),
        asOfDate: "2026-12-06",
        requestId: "req_service_1",
        query: {
          status: "ACTIVE",
          categoryId: CAT_SECURITY_ID,
          q: "Security",
          page: "2",
          limit: "10",
        },
        repoReturnItems: [],
        repoReturnTotal: 15,
      });

      expect(res.ok).toBe(true);
      expect(res.result.repoCalled).toBe(true);
      expect(res.result.repoCallKwargs).toEqual({
        organizationId: ORG_ALPHA_ID,
        authorizedScopes: ["GENERAL", "HR_POLICIES"],
        status: "ACTIVE",
        categoryId: CAT_SECURITY_ID,
        searchQuery: "Security",
        page: 2,
        limit: 10,
        asOfDate: "2026-12-06",
      });
      expect(res.result.response).toEqual({
        data: { items: [] },
        meta: { page: 2, limit: 10, total: 15 },
        requestId: "req_service_1",
      });
    });

    it("maps draft and published records into contract summaries without exposing internal scope fields", async () => {
      const res = await runPythonUnit("service.list_with_mock_repo", {
        caller: makeCaller(),
        asOfDate: "2026-12-06",
        requestId: "req_map_1",
        query: {},
        repoReturnTotal: 2,
        repoReturnItems: [
          {
            policyId: POLICY_ID,
            organizationId: ORG_ALPHA_ID,
            title: "Information Security Policy",
            categoryId: CAT_SECURITY_ID,
            versionNumber: 1,
            publicationStatus: "PUBLISHED",
            resourceScope: "GENERAL",
            effectiveStartDate: "2026-11-01",
            effectiveEndDate: null,
            draftId: null,
            versionId: VERSION_ID,
          },
          {
            policyId: "aaaaaaaa-0003-4000-8000-000000000003",
            organizationId: ORG_ALPHA_ID,
            title: "Draft Policy",
            categoryId: CAT_SECURITY_ID,
            versionNumber: 1,
            publicationStatus: "DRAFT",
            resourceScope: "HR_POLICIES",
            effectiveStartDate: null,
            effectiveEndDate: null,
            draftId: DRAFT_ID,
            versionId: null,
          },
        ],
      });

      expect(res.ok).toBe(true);
      expect(res.result.response.data.items).toEqual([
        {
          policyId: POLICY_ID,
          title: "Information Security Policy",
          categoryId: CAT_SECURITY_ID,
          versionNumber: 1,
          publicationStatus: "PUBLISHED",
          effectiveStatus: "ACTIVE",
          effectiveStartDate: "2026-11-01",
          effectiveEndDate: null,
          draftId: null,
          versionId: VERSION_ID,
        },
        {
          policyId: "aaaaaaaa-0003-4000-8000-000000000003",
          title: "Draft Policy",
          categoryId: CAT_SECURITY_ID,
          versionNumber: 1,
          publicationStatus: "DRAFT",
          effectiveStatus: null,
          effectiveStartDate: null,
          effectiveEndDate: null,
          draftId: DRAFT_ID,
          versionId: null,
        },
      ]);
      expect(res.result.response.data.items[0]).not.toHaveProperty("resourceScope");
      expect(res.result.response.data.items[0]).not.toHaveProperty("organizationId");
    });

    it.each([
      { asOfDate: "2026-10-31", expectedStatus: "UPCOMING" },
      { asOfDate: "2026-11-01", expectedStatus: "ACTIVE" },
      { asOfDate: "2026-11-30", expectedStatus: "ACTIVE" },
      { asOfDate: "2026-12-01", expectedStatus: "EXPIRED" },
    ])(
      "computes boundary effectiveStatus=$expectedStatus for injected clock date $asOfDate",
      async ({ asOfDate, expectedStatus }) => {
        const res = await runPythonUnit("service.list_with_mock_repo", {
          caller: makeCaller(),
          asOfDate,
          query: {},
          repoReturnTotal: 1,
          repoReturnItems: [
            {
              policyId: POLICY_ID,
              organizationId: ORG_ALPHA_ID,
              title: "Boundary Policy",
              categoryId: CAT_SECURITY_ID,
              versionNumber: 1,
              publicationStatus: "PUBLISHED",
              resourceScope: "GENERAL",
              effectiveStartDate: "2026-11-01",
              effectiveEndDate: "2026-11-30",
              draftId: null,
              versionId: VERSION_ID,
            },
          ],
        });

        expect(res.ok).toBe(true);
        expect(res.result.response.data.items[0].effectiveStatus).toBe(expectedStatus);
      },
    );

    it("propagates unexpected repository exceptions without swallowing them", async () => {
      const res = await runPythonUnit("service.list_with_mock_repo", {
        caller: makeCaller(),
        asOfDate: "2026-12-06",
        query: {},
        raiseRepoError: "Database connection failed",
      });

      expect(res.ok).toBe(false);
      expect(res.repoCalled).toBe(true);
      expect(res.exception.type).toBe("RuntimeError");
      expect(res.exception.message).toContain("Database connection failed");
    });
  });
});
