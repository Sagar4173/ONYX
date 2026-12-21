export const APERTURE_STAGES = ["signal", "scan", "evidence", "gate"];

const clamp01 = (value) => Math.min(1, Math.max(0, value));

export function smoothstep(value) {
  const t = clamp01(value);
  return t * t * (3 - 2 * t);
}

export function stageIndexForProgress(progress) {
  const value = Number.isFinite(progress) ? clamp01(progress) : 0;
  if (value < 0.25) return 0;
  if (value < 0.5) return 1;
  if (value < 0.75) return 2;
  return 3;
}

const OPENNESS = [0.08, 0.65, 0.9, 0.45];
const FOCUS = [0, 0.5, 1, 1];
const RING_TURNS = [0, 0.25, 0.5, 0.75];
const SEAL = [0, 0, 0, 1];
const SWEEP = [0, 1, 1, 1];

const derived = (openness) => ({
  codeVisibility: clamp01((openness - 0.08) / (0.9 - 0.08)),
  nodeIntensity: clamp01((openness - 0.08) / (0.9 - 0.08)),
});

export function getApertureState(progress, { reduced = false, stacked = false } = {}) {
  const value = Number.isFinite(progress) ? clamp01(progress) : 0;
  const stageIndex = stageIndexForProgress(value);
  const local = clamp01((value - stageIndex * 0.25) / 0.25);

  if (reduced || stacked) {
    const stageOpenness = OPENNESS[stageIndex];
    const stageDerived = derived(stageOpenness);
    return {
      stageIndex,
      stage: APERTURE_STAGES[stageIndex],
      openness: stageOpenness,
      focus: FOCUS[stageIndex],
      sweep: 0,
      ringTurns: RING_TURNS[stageIndex],
      seal: SEAL[stageIndex],
      ...stageDerived,
    };
  }

  const eased = smoothstep(local);
  const previous = stageIndex === 0 ? 0 : stageIndex - 1;
  const startOpenness = OPENNESS[previous];
  const openness = startOpenness + (OPENNESS[stageIndex] - startOpenness) * eased;
  const startFocus = FOCUS[previous];
  const focus = startFocus + (FOCUS[stageIndex] - startFocus) * eased;
  const startRing = RING_TURNS[previous];
  const ringTurns = startRing + (RING_TURNS[stageIndex] - startRing) * eased;
  const startSeal = SEAL[previous];
  const seal = startSeal + (SEAL[stageIndex] - startSeal) * eased;
  const startSweep = SWEEP[previous];
  const sweep = startSweep + (SWEEP[stageIndex] - startSweep) * eased;
  const amount = derived(openness);

  return {
    stageIndex,
    stage: APERTURE_STAGES[stageIndex],
    openness,
    focus,
    sweep,
    ringTurns,
    seal,
    ...amount,
  };
}
