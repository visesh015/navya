import { describe, expect, it } from "vitest";
import { runPythonUnit } from "./helpers/python_runner.js";

const VALID_POLICY_ID = "a375e278-d874-5625-8aea-7aae08aa3cc8";
const VALID_CAT_ID = "9d90a666-5388-5b51-ac45-cbe6de0bb020";
const VALID_DRAFT_ID = "cccccccc-0003-4000-8000-000000000001";
const VALID_VERSION_ID = "5e5830e3-117e-50d3-8a26-5f14d838debd";

describe("ListPoliciesQueryParams schema", () => {
  it("applies default values when no filters are provided", async () => {
    const res = await runPythonUnit("schema.validate_query", { query: {} });
    expect(res.ok).toBe(true);
    expect(res.result).toEqual({
      status: "ALL",
      categoryId: null,
      q: null,
      page: 1,
      limit: 20,
    });
  });

  it.each(["ALL", "DRAFT", "PUBLISHED", "ACTIVE", "UPCOMING", "EXPIRED"])(
    "accepts valid status %s",
    async (status) => {
      const res = await runPythonUnit("schema.validate_query", { query: { status } });
      expect(res.ok).toBe(true);
      expect(res.result.status).toBe(status);
    },
  );

  it.each(["ARCHIVED", "DELETED", "active", ""])(
    "rejects unsupported status %s",
    async (status) => {
      const res = await runPythonUnit("schema.validate_query", { query: { status } });
      expect(res.ok).toBe(false);
      expect(res.exception.type).toBe("ValidationError");
    },
  );

  it("accepts valid categoryId UUID", async () => {
    const valid = await runPythonUnit("schema.validate_query", {
      query: { categoryId: VALID_CAT_ID },
    });
    expect(valid.ok).toBe(true);
    expect(valid.result.categoryId).toBe(VALID_CAT_ID);
  });

  it.each(["not-a-uuid", "12345", ""])(
    "rejects invalid categoryId UUID %s",
    async (invalid) => {
      const bad = await runPythonUnit("schema.validate_query", {
        query: { categoryId: invalid },
      });
      expect(bad.ok).toBe(false);
      expect(bad.exception.type).toBe("ValidationError");
    },
  );

  it.each([
    { input: "  leave  ", expected: "leave", label: "trimmed text" },
    { input: "a".repeat(200), expected: "a".repeat(200), label: "200 characters" },
  ])("accepts valid search text ($label)", async ({ input, expected }) => {
    const res = await runPythonUnit("schema.validate_query", {
      query: { q: input },
    });
    expect(res.ok).toBe(true);
    expect(res.result.q).toBe(expected);
  });

  it.each([
    { input: "", label: "empty" },
    { input: "   ", label: "whitespace-only" },
    { input: "\t\n", label: "tabs and newlines" },
    { input: "a".repeat(201), label: "exceeding 200 chars" },
  ])("rejects invalid search text ($label)", async ({ input }) => {
    const bad = await runPythonUnit("schema.validate_query", {
      query: { q: input },
    });
    expect(bad.ok).toBe(false);
    expect(bad.exception.type).toBe("ValidationError");
  });

  it.each([
    { page: 1, expected: 1 },
    { page: "1", expected: 1 },
    { page: "15", expected: 15 },
  ])("accepts valid page $page", async ({ page, expected }) => {
    const res = await runPythonUnit("schema.validate_query", {
      query: { page },
    });
    expect(res.ok).toBe(true);
    expect(res.result.page).toBe(expected);
  });

  it.each([0, "0", -1, "-5", "abc", "1.5", 1.5, true, ""])(
    "rejects invalid or malformed page %j",
    async (badPage) => {
      const res = await runPythonUnit("schema.validate_query", {
        query: { page: badPage },
      });
      expect(res.ok).toBe(false);
      expect(res.exception.type).toBe("ValidationError");
    },
  );

  it.each([
    { limit: 1, expected: 1 },
    { limit: "1", expected: 1 },
    { limit: 100, expected: 100 },
    { limit: "100", expected: 100 },
  ])("accepts valid limit $limit", async ({ limit, expected }) => {
    const res = await runPythonUnit("schema.validate_query", {
      query: { limit },
    });
    expect(res.ok).toBe(true);
    expect(res.result.limit).toBe(expected);
  });

  it.each([0, "0", 101, "101", -1, "abc", "10.5", true])(
    "rejects out-of-range or malformed limit %j",
    async (badLimit) => {
      const res = await runPythonUnit("schema.validate_query", {
        query: { limit: badLimit },
      });
      expect(res.ok).toBe(false);
      expect(res.exception.type).toBe("ValidationError");
    },
  );

  it("rejects unknown query parameters", async () => {
    const res = await runPythonUnit("schema.validate_query", {
      query: { status: "ACTIVE", unknownParam: "surprise" },
    });
    expect(res.ok).toBe(false);
    expect(res.exception.type).toBe("ValidationError");
  });
});

describe("PolicySummaryResponse schema", () => {
  it("accepts a valid draft summary response", async () => {
    const res = await runPythonUnit("schema.validate_summary", {
      summary: {
        policyId: VALID_POLICY_ID,
        title: "Remote Work Draft",
        categoryId: VALID_CAT_ID,
        versionNumber: 1,
        publicationStatus: "DRAFT",
        effectiveStatus: null,
        effectiveStartDate: null,
        effectiveEndDate: null,
        draftId: VALID_DRAFT_ID,
        versionId: null,
      },
    });
    expect(res.ok).toBe(true);
    expect(res.result.publicationStatus).toBe("DRAFT");
    expect(res.result.draftId).toBe(VALID_DRAFT_ID);
    expect(res.result.versionId).toBeNull();
  });

  it("accepts a valid published summary response", async () => {
    const res = await runPythonUnit("schema.validate_summary", {
      summary: {
        policyId: VALID_POLICY_ID,
        title: "Information Security Policy",
        categoryId: VALID_CAT_ID,
        versionNumber: 1,
        publicationStatus: "PUBLISHED",
        effectiveStatus: "ACTIVE",
        effectiveStartDate: "2026-11-01",
        effectiveEndDate: null,
        draftId: null,
        versionId: VALID_VERSION_ID,
      },
    });
    expect(res.ok).toBe(true);
    expect(res.result.publicationStatus).toBe("PUBLISHED");
    expect(res.result.effectiveStatus).toBe("ACTIVE");
    expect(res.result.versionId).toBe(VALID_VERSION_ID);
  });

  it.each([
    {
      name: "DRAFT with versionId",
      summary: {
        policyId: VALID_POLICY_ID,
        title: "Bad Draft",
        categoryId: VALID_CAT_ID,
        versionNumber: 1,
        publicationStatus: "DRAFT",
        effectiveStatus: null,
        draftId: VALID_DRAFT_ID,
        versionId: VALID_VERSION_ID,
      },
    },
    {
      name: "DRAFT with non-null effectiveStatus",
      summary: {
        policyId: VALID_POLICY_ID,
        title: "Bad Draft Status",
        categoryId: CAT_ID_OR_VALID(VALID_CAT_ID),
        versionNumber: 1,
        publicationStatus: "DRAFT",
        effectiveStatus: "ACTIVE",
        draftId: VALID_DRAFT_ID,
        versionId: null,
      },
    },
    {
      name: "PUBLISHED with draftId",
      summary: {
        policyId: VALID_POLICY_ID,
        title: "Bad Published",
        categoryId: VALID_CAT_ID,
        versionNumber: 1,
        publicationStatus: "PUBLISHED",
        effectiveStatus: "ACTIVE",
        effectiveStartDate: "2026-11-01",
        draftId: VALID_DRAFT_ID,
        versionId: VALID_VERSION_ID,
      },
    },
    {
      name: "PUBLISHED with null effectiveStatus",
      summary: {
        policyId: VALID_POLICY_ID,
        title: "Bad Published Status",
        categoryId: VALID_CAT_ID,
        versionNumber: 1,
        publicationStatus: "PUBLISHED",
        effectiveStatus: null,
        effectiveStartDate: "2026-11-01",
        draftId: null,
        versionId: VALID_VERSION_ID,
      },
    },
  ])("rejects invalid draft/version combination: $name", async ({ summary }) => {
    const res = await runPythonUnit("schema.validate_summary", { summary });
    expect(res.ok).toBe(false);
    expect(res.exception.type).toBe("ValidationError");
  });
});

function CAT_ID_OR_VALID(val) {
  return val;
}
