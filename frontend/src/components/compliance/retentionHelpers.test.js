import { describe, expect, it } from "vitest";
import { getProcessedCount } from "./retentionHelpers";

describe("getProcessedCount", () => {
  it("reads processed_count from the execution result", () => {
    expect(getProcessedCount({ execution_result: { processed_count: 12 } })).toBe(12);
  });

  it("falls back to the legacy items_processed field", () => {
    expect(getProcessedCount({ items_processed: 7 })).toBe(7);
  });

  it("returns zero when the response has no count", () => {
    expect(getProcessedCount({})).toBe(0);
    expect(getProcessedCount(undefined)).toBe(0);
  });
});
