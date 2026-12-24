import { describe, it, expect, vi, beforeEach } from "vitest";

const apiGet = vi.fn();
const getProjects = vi.fn();
const getReports = vi.fn();

vi.mock("./api", () => ({
  default: { get: (...args) => apiGet(...args) },
  projectsAPI: { getProjects: (...args) => getProjects(...args) },
  reportsAPI: { getReports: (...args) => getReports(...args) },
}));

import { dashboardAPI } from "./dashboardService";

describe("dashboardAPI.getQuickStats", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("reads the aggregated quick-stats endpoint instead of page slices", async () => {
    apiGet.mockResolvedValue({
      data: {
        totalProjects: 7,
        totalScans: 42,
        openIssues: 5,
        avgSecurityScore: 81.5,
        severityDistribution: { critical: 1, high: 4, medium: 2, low: 3, info: 0 },
        scoreTrend: 4,
      },
    });

    const stats = await dashboardAPI.getQuickStats();

    expect(apiGet).toHaveBeenCalledWith("/dashboard/quick-stats");
    expect(getProjects).not.toHaveBeenCalled();
    expect(getReports).not.toHaveBeenCalled();
    expect(stats).toMatchObject({
      totalProjects: 7,
      totalScans: 42,
      openIssues: 5,
      avgSecurityScore: 81.5,
      severityDistribution: { critical: 1, high: 4, medium: 2, low: 3, info: 0 },
    });
  });

  it("keeps the average score unknown (null) when the request fails", async () => {
    apiGet.mockRejectedValue(new Error("offline"));
    const consoleSpy = vi.spyOn(console, "error").mockImplementation(() => {});
    const stats = await dashboardAPI.getQuickStats();
    consoleSpy.mockRestore();
    expect(stats.avgSecurityScore).toBeNull();
    expect(stats.severityDistribution).toEqual({
      critical: 0,
      high: 0,
      medium: 0,
      low: 0,
      info: 0,
    });
  });
});
