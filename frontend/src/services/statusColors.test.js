import { describe, expect, it } from "vitest";

import { utils } from "./api";

describe("utils.getStatusColor", () => {
  it("maps partial scans to a warning tone distinct from completed and failed", () => {
    expect(utils.getStatusColor("partial")).toContain("amber");
    expect(utils.getStatusColor("partial")).not.toBe(utils.getStatusColor("completed"));
    expect(utils.getStatusColor("partial")).not.toBe(utils.getStatusColor("failed"));
  });
});
