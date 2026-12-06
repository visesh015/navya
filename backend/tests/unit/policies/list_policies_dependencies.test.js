import { describe, expect, it } from "vitest";
import { runPythonUnit } from "./helpers/python_runner.js";

const ORG_ALPHA_ID = "11111111-1111-4111-8111-111111111111";
const ORG_BETA_ID = "22222222-2222-4222-8222-222222222222";

const LOCAL_ENABLED_ENV = {
  APP_ENV: "local",
  EMP_ENABLE_MOCK_AUTH: "true",
};

describe("Policies dependencies and mock authentication", () => {
  describe("environment gating", () => {
    it("enables mock auth only when APP_ENV=local and EMP_ENABLE_MOCK_AUTH=true", async () => {
      const res = await runPythonUnit("dependencies.check_env", {
        env: LOCAL_ENABLED_ENV,
      });
      expect(res.ok).toBe(true);
      expect(res.result.mockAuthEnabled).toBe(true);
    });

    it.each([
      {
        name: "local environment with mock disabled",
        env: { APP_ENV: "local", EMP_ENABLE_MOCK_AUTH: "false" },
      },
      {
        name: "DEV environment",
        env: { APP_ENV: "DEV", EMP_ENABLE_MOCK_AUTH: "true" },
      },
      {
        name: "TEST environment",
        env: { APP_ENV: "TEST", EMP_ENABLE_MOCK_AUTH: "true" },
      },
      {
        name: "production environment",
        env: { APP_ENV: "production", EMP_ENABLE_MOCK_AUTH: "true" },
      },
    ])("disables mock auth and returns 503 DEPENDENCY_UNAVAILABLE in $name", async ({ env }) => {
      const check = await runPythonUnit("dependencies.check_env", { env });
      expect(check.ok).toBe(true);
      expect(check.result.mockAuthEnabled).toBe(false);

      const attempt = await runPythonUnit("dependencies.check_env", {
        env,
        attemptResolve: true,
        authorization: "Bearer mock-hr-authorized",
      });
      expect(attempt.ok).toBe(false);
      expect(attempt.exception.statusCode).toBe(503);
      expect(attempt.exception.code).toBe("DEPENDENCY_UNAVAILABLE");
    });
  });

  describe("bearer token resolution", () => {
    it.each([
      { name: "missing Authorization header", authorization: null },
      { name: "blank Authorization header", authorization: "   " },
      { name: "non-Bearer scheme", authorization: "Basic dXNlcjpwYXNz" },
      { name: "missing token after Bearer", authorization: "Bearer   " },
      { name: "malformed token with spaces", authorization: "Bearer token extra" },
      { name: "unknown token", authorization: "Bearer unknown-mock-token" },
    ])("rejects $name with 401 UNAUTHENTICATED", async ({ authorization }) => {
      const res = await runPythonUnit("dependencies.check_env", {
        env: LOCAL_ENABLED_ENV,
        attemptResolve: true,
        authorization,
      });

      expect(res.ok).toBe(false);
      expect(res.exception.statusCode).toBe(401);
      expect(res.exception.code).toBe("UNAUTHENTICATED");
    });

    it.each([
      {
        token: "mock-hr-authorized",
        expectedRole: "HR",
        expectedOrg: ORG_ALPHA_ID,
      },
      {
        token: "mock-admin-authorized",
        expectedRole: "Admin",
        expectedOrg: ORG_ALPHA_ID,
      },
      {
        token: "mock-super-admin-authorized",
        expectedRole: "Super Admin",
        expectedOrg: ORG_ALPHA_ID,
      },
      {
        token: "mock-hr-other-org",
        expectedRole: "HR",
        expectedOrg: ORG_BETA_ID,
      },
    ])(
      "resolves valid token $token to expected role and isolated organization",
      async ({ token, expectedRole, expectedOrg }) => {
        const res = await runPythonUnit("dependencies.check_env", {
          env: LOCAL_ENABLED_ENV,
          attemptResolve: true,
          authorization: `Bearer ${token}`,
        });

        expect(res.ok).toBe(true);
        expect(res.result.caller.role).toBe(expectedRole);
        expect(res.result.caller.organizationId).toBe(expectedOrg);
        expect(res.result.caller.isActive).toBe(true);
      },
    );
  });

  describe("listing authorization dependency", () => {
    it.each([
      { name: "Employee", token: "mock-employee" },
      { name: "HR without listing permission", token: "mock-hr-no-permission" },
      { name: "Admin without listing permission", token: "mock-admin-no-permission" },
      { name: "Super Admin without listing permission", token: "mock-super-admin-no-permission" },
      { name: "Inactive caller", token: "mock-inactive-caller" },
    ])("denies $name with 403 ACCESS_DENIED", async ({ token }) => {
      const res = await runPythonUnit("dependencies.authorize_token", { token });
      expect(res.ok).toBe(false);
      expect(res.exception.statusCode).toBe(403);
      expect(res.exception.code).toBe("ACCESS_DENIED");
    });

    it("grants isolated Org Beta access to mock-hr-other-org", async () => {
      const res = await runPythonUnit("dependencies.authorize_token", {
        token: "mock-hr-other-org",
      });
      expect(res.ok).toBe(true);
      expect(res.result.organizationId).toBe(ORG_BETA_ID);
    });
  });
});
