import { describe, expect, it } from "vitest";
import { runPythonUnit } from "./helpers/python_runner.js";

const ORG_ID = "11111111-1111-4111-8111-111111111111";
const CAT_ID = "9d90a666-5388-5b51-ac45-cbe6de0bb020";
const POLICY_ID = "a375e278-d874-5625-8aea-7aae08aa3cc8";
const DRAFT_ID = "cccccccc-0003-4000-8000-000000000001";
const VERSION_ID = "5e5830e3-117e-50d3-8a26-5f14d838debd";

describe("PolicyReadProjection model", () => {
  it("constructs a valid draft record with effectiveStatus=null", async () => {
    const res = await runPythonUnit("model.construct_and_resolve", {
      asOfDate: "2026-12-06",
      record: {
        policyId: POLICY_ID,
        organizationId: ORG_ID,
        title: "Remote Work Policy",
        categoryId: CAT_ID,
        versionNumber: 1,
        publicationStatus: "DRAFT",
        resourceScope: "GENERAL",
        effectiveStartDate: null,
        effectiveEndDate: null,
        draftId: DRAFT_ID,
        versionId: null,
      },
    });

    expect(res.ok).toBe(true);
    expect(res.result.projection.publicationStatus).toBe("DRAFT");
    expect(res.result.projection.draftId).toBe(DRAFT_ID);
    expect(res.result.projection.versionId).toBeNull();
    expect(res.result.effectiveStatus).toBeNull();
  });

  it.each([
    { asOfDate: "2026-10-31", expected: "UPCOMING" },
    { asOfDate: "2026-11-01", expected: "ACTIVE" },
    { asOfDate: "2026-12-31", expected: "ACTIVE" },
    { asOfDate: "2027-01-01", expected: "EXPIRED" },
  ])(
    "resolves published effective status at boundary date $asOfDate as $expected",
    async ({ asOfDate, expected }) => {
      const res = await runPythonUnit("model.construct_and_resolve", {
        asOfDate,
        record: {
          policyId: POLICY_ID,
          organizationId: ORG_ID,
          title: "Information Security Policy",
          categoryId: CAT_ID,
          versionNumber: 1,
          publicationStatus: "PUBLISHED",
          resourceScope: "GENERAL",
          effectiveStartDate: "2026-11-01",
          effectiveEndDate: "2026-12-31",
          draftId: null,
          versionId: VERSION_ID,
        },
      });

      expect(res.ok).toBe(true);
      expect(res.result.projection.publicationStatus).toBe("PUBLISHED");
      expect(res.result.effectiveStatus).toBe(expected);
    },
  );

  it("keeps open-ended published policy ACTIVE when effectiveEndDate is null", async () => {
    const res = await runPythonUnit("model.construct_and_resolve", {
      asOfDate: "2030-05-01",
      record: {
        policyId: POLICY_ID,
        organizationId: ORG_ID,
        title: "Open Ended Policy",
        categoryId: CAT_ID,
        versionNumber: 1,
        publicationStatus: "PUBLISHED",
        resourceScope: "GENERAL",
        effectiveStartDate: "2026-11-01",
        effectiveEndDate: null,
        draftId: null,
        versionId: VERSION_ID,
      },
    });

    expect(res.ok).toBe(true);
    expect(res.result.effectiveStatus).toBe("ACTIVE");
  });

  it.each([
    {
      name: "draft with versionId",
      record: {
        policyId: POLICY_ID,
        organizationId: ORG_ID,
        title: "Invalid Draft",
        categoryId: CAT_ID,
        versionNumber: 1,
        publicationStatus: "DRAFT",
        resourceScope: "GENERAL",
        draftId: DRAFT_ID,
        versionId: VERSION_ID,
      },
    },
    {
      name: "draft missing draftId",
      record: {
        policyId: POLICY_ID,
        organizationId: ORG_ID,
        title: "Invalid Draft",
        categoryId: CAT_ID,
        versionNumber: 1,
        publicationStatus: "DRAFT",
        resourceScope: "GENERAL",
        draftId: null,
        versionId: null,
      },
    },
    {
      name: "published with draftId",
      record: {
        policyId: POLICY_ID,
        organizationId: ORG_ID,
        title: "Invalid Published",
        categoryId: CAT_ID,
        versionNumber: 1,
        publicationStatus: "PUBLISHED",
        resourceScope: "GENERAL",
        effectiveStartDate: "2026-11-01",
        draftId: DRAFT_ID,
        versionId: VERSION_ID,
      },
    },
    {
      name: "published missing effectiveStartDate",
      record: {
        policyId: POLICY_ID,
        organizationId: ORG_ID,
        title: "Invalid Published",
        categoryId: CAT_ID,
        versionNumber: 1,
        publicationStatus: "PUBLISHED",
        resourceScope: "GENERAL",
        effectiveStartDate: null,
        draftId: null,
        versionId: VERSION_ID,
      },
    },
    {
      name: "blank title",
      record: {
        policyId: POLICY_ID,
        organizationId: ORG_ID,
        title: "   ",
        categoryId: CAT_ID,
        versionNumber: 1,
        publicationStatus: "DRAFT",
        resourceScope: "GENERAL",
        draftId: DRAFT_ID,
      },
    },
    {
      name: "versionNumber less than 1",
      record: {
        policyId: POLICY_ID,
        organizationId: ORG_ID,
        title: "Policy",
        categoryId: CAT_ID,
        versionNumber: 0,
        publicationStatus: "DRAFT",
        resourceScope: "GENERAL",
        draftId: DRAFT_ID,
      },
    },
    {
      name: "effectiveEndDate earlier than effectiveStartDate",
      record: {
        policyId: POLICY_ID,
        organizationId: ORG_ID,
        title: "Policy",
        categoryId: CAT_ID,
        versionNumber: 1,
        publicationStatus: "PUBLISHED",
        resourceScope: "GENERAL",
        effectiveStartDate: "2026-12-01",
        effectiveEndDate: "2026-11-01",
        versionId: VERSION_ID,
      },
    },
  ])("rejects invariant violation: $name", async ({ record }) => {
    const res = await runPythonUnit("model.construct_and_resolve", { record });
    expect(res.ok).toBe(false);
    expect(res.exception.type).toBe("ValueError");
  });
});
