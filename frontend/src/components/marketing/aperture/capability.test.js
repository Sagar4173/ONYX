import { describe, expect, it } from "vitest";
import { canUseAperture } from "./capability";

const base = { width: 1440, height: 900, reducedMotion: false, webgl2: true };

describe("aperture capability", () => {
  it("requires the approved desktop viewport, motion preference, and WebGL 2", () => {
    expect(canUseAperture(base)).toBe(true);
    expect(canUseAperture({ ...base, width: 1023 })).toBe(false);
    expect(canUseAperture({ ...base, height: 599 })).toBe(false);
    expect(canUseAperture({ ...base, reducedMotion: true })).toBe(false);
    expect(canUseAperture({ ...base, webgl2: false })).toBe(false);
    expect(canUseAperture({ ...base, width: 1024, height: 600 })).toBe(true);
  });
});
