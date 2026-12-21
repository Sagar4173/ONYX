import { describe, expect, it } from "vitest";
import { getApertureState, stageIndexForProgress } from "./apertureState";

describe("apertureState", () => {
  it("maps boundaries and clamps out-of-range progress", () => {
    expect([-1, 0, 0.249, 0.25, 0.499, 0.5, 0.749, 0.75, 1, 2].map(stageIndexForProgress)).toEqual([
      0, 0, 0, 1, 1, 2, 2, 3, 3, 3,
    ]);
    expect(getApertureState(-5).stageIndex).toBe(0);
    expect(getApertureState(5).stageIndex).toBe(3);
    expect(getApertureState(Number.NaN).stageIndex).toBe(0);
  });

  it("returns deterministic, finite state with the expected shape", () => {
    const keys = [
      "stageIndex",
      "stage",
      "openness",
      "focus",
      "sweep",
      "ringTurns",
      "seal",
      "codeVisibility",
      "nodeIntensity",
    ];
    const a = getApertureState(0.62);
    const b = getApertureState(0.62);
    expect(Object.keys(a)).toEqual(keys);
    expect(a).toEqual(b);
    expect(a.stage).toBe("evidence");
    for (const value of Object.values(a)) {
      if (typeof value === "number") expect(Number.isFinite(value)).toBe(true);
    }
  });

  it("eases openness to the act targets and keeps each act monotonic", () => {
    expect(getApertureState(0).openness).toBeCloseTo(0.08);
    expect(getApertureState(0.25).openness).toBeCloseTo(0.08);
    expect(getApertureState(0.5).openness).toBeCloseTo(0.65);
    expect(getApertureState(0.75).openness).toBeCloseTo(0.9);
    expect(getApertureState(1).openness).toBeCloseTo(0.45);

    const sample = (from, to) =>
      Array.from(
        { length: 10 },
        (_, index) => getApertureState(from + ((to - from) * index) / 9).openness
      );
    const nonDecreasing = (values) =>
      values.every((value, index) => index === 0 || value >= values[index - 1] - 1e-9);
    expect(nonDecreasing(sample(0, 0.2499))).toBe(true);
    expect(nonDecreasing(sample(0.25, 0.4999))).toBe(true);
    expect(nonDecreasing(sample(0.5, 0.7499))).toBe(true);
    const gate = sample(0.75, 1);
    expect(gate.every((value, index) => index === 0 || value <= gate[index - 1] + 1e-9)).toBe(true);
  });

  it("keeps seal off before Gate and settles seal/openness in Gate", () => {
    expect(getApertureState(0.74).seal).toBe(0);
    expect(getApertureState(0.75).seal).toBe(0);
    expect(getApertureState(0.9).seal).toBeGreaterThan(0);
    expect(getApertureState(1).seal).toBe(1);
    expect(getApertureState(0.1).focus).toBe(0);
    expect(getApertureState(1).focus).toBe(1);
  });

  it("returns static stage targets for reduced motion or stacked mode", () => {
    const state = getApertureState(0.62, { reduced: true });
    expect(state.stageIndex).toBe(2);
    expect(state.openness).toBeCloseTo(0.9);
    expect(state.focus).toBe(1);
    expect(state.sweep).toBe(0);
    expect(state.ringTurns).toBeCloseTo(0.5);
    expect(getApertureState(0.9, { stacked: true }).seal).toBe(1);
  });
});
