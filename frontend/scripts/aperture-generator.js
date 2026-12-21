import { createApertureScene } from "/src/components/marketing/aperture/apertureScene.js";

const stage = document.getElementById("stage");
const scene = createApertureScene({ preserveDrawingBuffer: true });
scene.mount(stage);
scene.resize();

const evidence = {
  stageIndex: 2,
  stage: "evidence",
  openness: 0.9,
  focus: 1,
  sweep: 1,
  ringTurns: 0.5,
  seal: 0,
  codeVisibility: 1,
  nodeIntensity: 1,
};

window.__renderAperture = (state) => {
  scene.setState({ ...evidence, ...state }, { immediate: true });
  return scene.capture();
};

window.__apertureReady = true;
