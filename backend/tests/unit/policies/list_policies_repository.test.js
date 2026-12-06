import { describe, expect, it } from "vitest";
import { runPythonUnit } from "./helpers/python_runner.js";

const ORG_ALPHA_ID = "11111111-1111-4111-8111-111111111111";
const ORG_BETA_ID = "22222222-2222-4222-8222-222222222222";

const CAT_SECURITY_ID = "9d90a666-5388-5b51-ac45-cbe6de0bb020";
const CAT_LEAVE_ID = "33333333-3333-4333-8333-333333333331";
const CAT_BETA_GENERAL_ID = "44444444-4444-4444-8444-444444444441";

const REFERENCE_DATE = "2026-12-06";
const HR_SCOPES = ["GENERAL", "HR_POLICIES"];
const ALL_ALPHA_SCOPES = ["GENERAL", "HR_POLICIES", "EXECUTIVE_RESTRICTED"];

describe("InMemoryPolicyRepository", () => {
  describe("organization and resource scope isolation", () => {
    it("retrieves only authorized organization records and excludes other organizations", async () => {
      const res = await runPythonUnit("repository.list", {
        organizationId: ORG_ALPHA_ID,
        authorizedScopes: ALL_ALPHA_SCOPES,
        asOfDate: REFERENCE_DATE,
      });

      expect(res.ok).toBe(true);
      expect(res.result.total).toBe(9);
      expect(res.result.items.every((item) => item.organizationId === ORG_ALPHA_ID)).toBe(true);
      expect(res.result.items.some((item) => item.title.startsWith("Beta"))).toBe(false);
    });

    it("excludes records outside authorized resource scopes and excludes them from total", async () => {
      const res = await runPythonUnit("repository.list", {
        organizationId: ORG_ALPHA_ID,
        authorizedScopes: HR_SCOPES,
        asOfDate: REFERENCE_DATE,
      });

      expect(res.ok).toBe(true);
      expect(res.result.total).toBe(8);
      expect(
        res.result.items.some((item) => item.title === "Executive Compensation Policy"),
      ).toBe(false);
    });

    it("isolates Org Beta records when queried as Org Beta caller", async () => {
      const res = await runPythonUnit("repository.list", {
        organizationId: ORG_BETA_ID,
        authorizedScopes: HR_SCOPES,
        asOfDate: REFERENCE_DATE,
      });

      expect(res.ok).toBe(true);
      expect(res.result.total).toBe(2);
      expect(res.result.items.map((item) => item.title)).toEqual([
        "Beta Leave Policy",
        "Beta Security Draft",
      ]);
    });
  });

  describe("status filtering", () => {
    it.each([
      { status: "ALL", expectedCount: 8 },
      { status: "DRAFT", expectedCount: 2 },
      { status: "PUBLISHED", expectedCount: 6 },
      { status: "ACTIVE", expectedCount: 3 },
      { status: "UPCOMING", expectedCount: 1 },
      { status: "EXPIRED", expectedCount: 2 },
    ])("filters by status=$status accurately", async ({ status, expectedCount }) => {
      const res = await runPythonUnit("repository.list", {
        organizationId: ORG_ALPHA_ID,
        authorizedScopes: HR_SCOPES,
        status,
        asOfDate: REFERENCE_DATE,
      });

      expect(res.ok).toBe(true);
      expect(res.result.total).toBe(expectedCount);
      expect(res.result.items).toHaveLength(expectedCount);
    });
  });

  describe("title searching", () => {
    it("matches exact policy title", async () => {
      const exact = await runPythonUnit("repository.list", {
        organizationId: ORG_ALPHA_ID,
        authorizedScopes: HR_SCOPES,
        searchQuery: "Information Security Policy",
        asOfDate: REFERENCE_DATE,
      });
      expect(exact.ok).toBe(true);
      expect(exact.result.total).toBe(1);
      expect(exact.result.items[0].title).toBe("Information Security Policy");
    });

    it("matches partial titles case-insensitively", async () => {
      const partialCaseInsensitive = await runPythonUnit("repository.list", {
        organizationId: ORG_ALPHA_ID,
        authorizedScopes: HR_SCOPES,
        searchQuery: "lEaVe",
        asOfDate: REFERENCE_DATE,
      });
      expect(partialCaseInsensitive.ok).toBe(true);
      expect(partialCaseInsensitive.result.total).toBe(4);
      expect(partialCaseInsensitive.result.items.map((item) => item.title)).toEqual([
        "Annual Leave Policy",
        "Annual Leave Policy",
        "Parental Leave Policy",
        "Remote Work and Leave Guidelines",
      ]);
    });

    it("returns empty items and total=0 when no titles match", async () => {
      const noMatch = await runPythonUnit("repository.list", {
        organizationId: ORG_ALPHA_ID,
        authorizedScopes: HR_SCOPES,
        searchQuery: "nonexistent-policy-xyz",
        asOfDate: REFERENCE_DATE,
      });
      expect(noMatch.ok).toBe(true);
      expect(noMatch.result.total).toBe(0);
      expect(noMatch.result.items).toEqual([]);
    });
  });

  describe("category filtering", () => {
    it("filters policies belonging to a matching authorized category", async () => {
      const leaveAll = await runPythonUnit("repository.list", {
        organizationId: ORG_ALPHA_ID,
        authorizedScopes: HR_SCOPES,
        categoryId: CAT_LEAVE_ID,
        asOfDate: REFERENCE_DATE,
      });
      expect(leaveAll.ok).toBe(true);
      expect(leaveAll.result.total).toBe(3);
    });

    it("combines categoryId and status filters", async () => {
      const leaveActive = await runPythonUnit("repository.list", {
        organizationId: ORG_ALPHA_ID,
        authorizedScopes: HR_SCOPES,
        categoryId: CAT_LEAVE_ID,
        status: "ACTIVE",
        asOfDate: REFERENCE_DATE,
      });
      expect(leaveActive.ok).toBe(true);
      expect(leaveActive.result.total).toBe(1);
      expect(leaveActive.result.items[0].versionNumber).toBe(2);
    });

    it("prevents cross-organization category leakage", async () => {
      const crossOrgCategory = await runPythonUnit("repository.list", {
        organizationId: ORG_ALPHA_ID,
        authorizedScopes: ALL_ALPHA_SCOPES,
        categoryId: CAT_BETA_GENERAL_ID,
        asOfDate: REFERENCE_DATE,
      });
      expect(crossOrgCategory.ok).toBe(true);
      expect(crossOrgCategory.result.total).toBe(0);
      expect(crossOrgCategory.result.items).toEqual([]);
    });

    it("respects scope restrictions within a matching category", async () => {
      const hiddenScopeCategory = await runPythonUnit("repository.list", {
        organizationId: ORG_ALPHA_ID,
        authorizedScopes: HR_SCOPES,
        categoryId: CAT_SECURITY_ID,
        asOfDate: REFERENCE_DATE,
      });
      expect(hiddenScopeCategory.ok).toBe(true);
      expect(hiddenScopeCategory.result.total).toBe(1);
      expect(hiddenScopeCategory.result.items[0].title).toBe("Information Security Policy");
    });
  });

  describe("pagination and deterministic ordering", () => {
    it("paginates deterministically across pages and preserves pre-pagination total", async () => {
      const [page1, page2, page3, page4] = await Promise.all([
        runPythonUnit("repository.list", {
          organizationId: ORG_ALPHA_ID,
          authorizedScopes: HR_SCOPES,
          page: 1,
          limit: 3,
          asOfDate: REFERENCE_DATE,
        }),
        runPythonUnit("repository.list", {
          organizationId: ORG_ALPHA_ID,
          authorizedScopes: HR_SCOPES,
          page: 2,
          limit: 3,
          asOfDate: REFERENCE_DATE,
        }),
        runPythonUnit("repository.list", {
          organizationId: ORG_ALPHA_ID,
          authorizedScopes: HR_SCOPES,
          page: 3,
          limit: 3,
          asOfDate: REFERENCE_DATE,
        }),
        runPythonUnit("repository.list", {
          organizationId: ORG_ALPHA_ID,
          authorizedScopes: HR_SCOPES,
          page: 4,
          limit: 3,
          asOfDate: REFERENCE_DATE,
        }),
      ]);

      expect(page1.result.total).toBe(8);
      expect(page1.result.items).toHaveLength(3);
      expect(page2.result.items).toHaveLength(3);
      expect(page3.result.items).toHaveLength(2);
      expect(page4.result.items).toHaveLength(0);
      expect(page4.result.total).toBe(8);

      const combinedTitles = [
        ...page1.result.items,
        ...page2.result.items,
        ...page3.result.items,
      ].map((item) => `${item.title}#v${item.versionNumber}`);

      expect(combinedTitles).toEqual([
        "Annual Leave Policy#v1",
        "Annual Leave Policy#v2",
        "Code of Conduct#v1",
        "Code of Conduct#v2",
        "Information Security Policy#v1",
        "Legacy Travel Policy#v1",
        "Parental Leave Policy#v1",
        "Remote Work and Leave Guidelines#v1",
      ]);
    });
  });

  describe("data integrity and instance isolation", () => {
    it("does not mutate stored records during retrieval", async () => {
      const res = await runPythonUnit("repository.list", {
        organizationId: ORG_ALPHA_ID,
        authorizedScopes: HR_SCOPES,
        asOfDate: REFERENCE_DATE,
      });
      expect(res.ok).toBe(true);
      expect(res.result.mutated).toBe(false);
    });

    it("keeps independent repository instances isolated", async () => {
      const res = await runPythonUnit("repository.isolation_check", {
        organizationId: ORG_ALPHA_ID,
        authorizedScopes: ["GENERAL"],
        asOfDate: REFERENCE_DATE,
        recordA: {
          policyId: "10000000-0000-4000-8000-000000000001",
          organizationId: ORG_ALPHA_ID,
          title: "Repo One Policy",
          categoryId: CAT_SECURITY_ID,
          versionNumber: 1,
          publicationStatus: "DRAFT",
          resourceScope: "GENERAL",
          draftId: "20000000-0000-4000-8000-000000000001",
        },
        recordB: {
          policyId: "10000000-0000-4000-8000-000000000002",
          organizationId: ORG_ALPHA_ID,
          title: "Repo Two Policy",
          categoryId: CAT_SECURITY_ID,
          versionNumber: 1,
          publicationStatus: "DRAFT",
          resourceScope: "GENERAL",
          draftId: "20000000-0000-4000-8000-000000000002",
        },
      });

      expect(res.ok).toBe(true);
      expect(res.result.repoOneTitles).toEqual(["Repo One Policy"]);
      expect(res.result.repoTwoTitles).toEqual(["Repo Two Policy"]);
    });
  });
});
