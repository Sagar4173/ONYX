export const canUseAperture = ({ width, height, reducedMotion, webgl2 }) =>
  width >= 1024 && height >= 600 && !reducedMotion && Boolean(webgl2);

export function probeWebGL2(doc = typeof document === "undefined" ? null : document) {
  if (!doc) return false;
  let canvas;
  try {
    canvas = doc.createElement("canvas");
    const context = canvas.getContext("webgl2");
    if (!context) return false;
    context.getExtension("WEBGL_lose_context")?.loseContext();
    return true;
  } catch {
    return false;
  } finally {
    canvas = null;
  }
}
