import { describe, it, expect, vi, beforeEach } from "vitest";
import { enterpriseAPI, api } from "./api";

describe("enterpriseAPI routing", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it("uses the retention policy CRUD and execution paths", async () => {
    const getSpy = vi.spyOn(api, "get").mockResolvedValue({ data: { policies: [] } });
    const postSpy = vi.spyOn(api, "post").mockResolvedValue({ data: { success: true } });
    const putSpy = vi.spyOn(api, "put").mockResolvedValue({ data: { success: true } });
    const deleteSpy = vi.spyOn(api, "delete").mockResolvedValue({ data: { success: true } });

    await enterpriseAPI.getRetentionPolicies();
    await enterpriseAPI.createRetentionPolicy({ policy_type: "scan_results" });
    await enterpriseAPI.updateRetentionPolicy("policy-1", { enabled: false });
    await enterpriseAPI.deleteRetentionPolicy("policy-1");
    await enterpriseAPI.executeRetentionPolicy("policy-1");

    expect(getSpy).toHaveBeenCalledWith("/enterprise/retention-policies", {
      params: {},
    });
    expect(postSpy).toHaveBeenCalledWith("/enterprise/retention/policies", {
      policy_type: "scan_results",
    });
    expect(putSpy).toHaveBeenCalledWith("/enterprise/retention/policies/policy-1", {
      enabled: false,
    });
    expect(deleteSpy).toHaveBeenCalledWith("/enterprise/retention/policies/policy-1");
    expect(postSpy).toHaveBeenCalledWith("/enterprise/retention/policies/policy-1/execute");
  });

  it("exports a compliance assessment as JSON", async () => {
    const getSpy = vi.spyOn(api, "get").mockResolvedValue({
      data: { success: true, assessment: { id: "assessment-1" } },
    });

    const result = await enterpriseAPI.exportComplianceReport({
      assessmentId: "assessment-1",
    });

    expect(getSpy).toHaveBeenCalledWith("/enterprise/compliance/assessments/assessment-1/export", {
      params: { format: "json" },
    });
    expect(result.assessment.id).toBe("assessment-1");
  });

  it("requests the authenticated security trends dashboard", async () => {
    const getSpy = vi.spyOn(api, "get").mockResolvedValue({
      data: { success: true, data: {} },
    });

    await enterpriseAPI.getSecurityTrendsDashboard({
      project_id: "project-1",
      ignored: undefined,
    });

    expect(getSpy).toHaveBeenCalledWith("/enterprise-security/trends/dashboard", {
      params: { project_id: "project-1" },
    });
  });
});
