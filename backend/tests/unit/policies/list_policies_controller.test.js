import { describe, expect, it } from "vitest";
import { runPythonUnit } from "./helpers/python_runner.js";

const CAT_ID = "9d90a666-5388-5b51-ac45-cbe6de0bb020";
const POLICY_ID = "a375e278-d874-5625-8aea-7aae08aa3cc8";
const VERSION_ID = "5e5830e3-117e-50d3-8a26-5f14d838debd";

describe("ListPolicies controller and exception helpers (direct function-level)", () => {
  describe("resolve_request_id", () => {
    it("generates a fallback requestId when X-Request-Id is omitted", async () => {
      const res = await runPythonUnit("controller.resolve_request_id", {
        rawRequestId: null,
      });
      expect(res.ok).toBe(true);
      expect(res.result.requestId).toMatch(/^req_[0-9a-f]{12}$/);
    });

    it("preserves a valid X-Request-Id header", async () => {
      const res = await runPythonUnit("controller.resolve_request_id", {
        rawRequestId: "req_custom_101",
      });
      expect(res.ok).toBe(true);
      expect(res.result.requestId).toBe("req_custom_101");
    });

    it.each([
      { name: "empty string", rawRequestId: "" },
      { name: "whitespace-only string", rawRequestId: "   " },
      { name: "exceeds 128 characters", rawRequestId: "r".repeat(129) },
    ])("rejects invalid X-Request-Id ($name) with 400 INVALID_HEADER", async ({ rawRequestId }) => {
      const res = await runPythonUnit("controller.resolve_request_id", {
        rawRequestId,
      });
      expect(res.ok).toBe(false);
      expect(res.exception.statusCode).toBe(400);
      expect(res.exception.code).toBe("INVALID_HEADER");
    });
  });

  describe("build_error_envelope", () => {
    it("builds the standard error envelope contract", async () => {
      const res = await runPythonUnit("controller.build_error_envelope", {
        code: "VALIDATION_ERROR",
        message: "Validation failed",
        details: [{ field: "query.limit", issue: "Must be between 1 and 100" }],
        requestId: "req_102",
      });
      expect(res.ok).toBe(true);
      expect(res.result).toEqual({
        error: {
          code: "VALIDATION_ERROR",
          message: "Validation failed",
          details: [{ field: "query.limit", issue: "Must be between 1 and 100" }],
        },
        requestId: "req_102",
      });
    });
  });

  describe("parse_list_policies_query", () => {
    it("rejects unknown query parameters with 400 INVALID_QUERY", async () => {
      const res = await runPythonUnit("controller.parse_query", {
        queryItems: [["unknown", "value"]],
      });
      expect(res.ok).toBe(false);
      expect(res.exception.statusCode).toBe(400);
      expect(res.exception.code).toBe("INVALID_QUERY");
    });

    it("rejects duplicate query parameters with 400 INVALID_QUERY", async () => {
      const res = await runPythonUnit("controller.parse_query", {
        queryItems: [
          ["status", "ACTIVE"],
          ["status", "DRAFT"],
        ],
      });
      expect(res.ok).toBe(false);
      expect(res.exception.statusCode).toBe(400);
      expect(res.exception.code).toBe("INVALID_QUERY");
    });

    it("maps schema constraint errors to 422 VALIDATION_ERROR", async () => {
      const res = await runPythonUnit("controller.parse_query", {
        queryItems: [["limit", "101"]],
      });
      expect(res.ok).toBe(false);
      expect(res.exception.statusCode).toBe(422);
      expect(res.exception.code).toBe("VALIDATION_ERROR");
      expect(res.exception.details[0].field).toBe("query.limit");
    });
  });

  describe("controller-to-service delegation", () => {
    it("delegates validated query and caller to ListPoliciesService and returns 200 JSONResponse", async () => {
      const serviceResponse = {
        data: {
          items: [
            {
              policyId: POLICY_ID,
              title: "Information Security Policy",
              categoryId: CAT_ID,
              versionNumber: 1,
              publicationStatus: "PUBLISHED",
              effectiveStatus: "ACTIVE",
              effectiveStartDate: "2026-11-01",
              effectiveEndDate: null,
              draftId: null,
              versionId: VERSION_ID,
            },
          ],
        },
        meta: { page: 1, limit: 10, total: 1 },
        requestId: "req_101",
      };

      const res = await runPythonUnit("controller.delegate", {
        token: "mock-hr-authorized",
        xRequestId: "req_101",
        queryItems: [
          ["status", "ACTIVE"],
          ["q", "Security"],
          ["page", "1"],
          ["limit", "10"],
        ],
        serviceResponse,
      });

      expect(res.ok).toBe(true);
      expect(res.result.statusCode).toBe(200);
      expect(res.result.headerRequestId).toBe("req_101");
      expect(res.result.serviceCalled).toBe(true);
      expect(res.result.serviceRequestId).toBe("req_101");
      expect(res.result.serviceQuery).toEqual({
        status: "ACTIVE",
        categoryId: null,
        q: "Security",
        page: 1,
        limit: 10,
      });
      expect(res.result.body).toEqual(serviceResponse);
    });

    it("rejects non-empty request body on GET with 400 MALFORMED_QUERY", async () => {
      const res = await runPythonUnit("controller.delegate", {
        token: "mock-hr-authorized",
        xRequestId: "req_body_err",
        bodyText: '{"unexpected": true}',
        serviceResponse: {
          data: { items: [] },
          meta: { page: 1, limit: 20, total: 0 },
          requestId: "req_body_err",
        },
      });

      expect(res.ok).toBe(false);
      expect(res.exception.statusCode).toBe(400);
      expect(res.exception.code).toBe("MALFORMED_QUERY");
    });
  });
});
