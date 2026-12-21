import * as THREE from "three";

const BG = 0x0b0c0d;
const BRASS = 0xb98b3e;
const GUNMETAL = 0x202426;
const DEFAULT_STATE = {
  stageIndex: 0,
  stage: "signal",
  openness: 0.08,
  focus: 0,
  sweep: 0,
  ringTurns: 0,
  seal: 0,
  codeVisibility: 0,
  nodeIntensity: 0,
  tiltX: 0,
  tiltY: 0,
};

const clamp01 = (value) => Math.min(1, Math.max(0, value));
const lerp = (a, b, amount) => a + (b - a) * amount;

function makeGradientTexture() {
  const canvas = document.createElement("canvas");
  canvas.width = 512;
  canvas.height = 512;
  const ctx = canvas.getContext("2d");
  const gradient = ctx.createRadialGradient(256, 210, 30, 256, 256, 300);
  gradient.addColorStop(0, "#202426");
  gradient.addColorStop(0.55, "#121415");
  gradient.addColorStop(1, "#0b0c0d");
  ctx.fillStyle = gradient;
  ctx.fillRect(0, 0, 512, 512);
  const texture = new THREE.CanvasTexture(canvas);
  texture.colorSpace = THREE.SRGBColorSpace;
  return texture;
}

function makeSignalTexture() {
  const canvas = document.createElement("canvas");
  canvas.width = 1024;
  canvas.height = 1024;
  const ctx = canvas.getContext("2d");
  ctx.fillStyle = "#0c0f10";
  ctx.fillRect(0, 0, 1024, 1024);
  ctx.font = "22px monospace";
  ctx.fillStyle = "rgba(168, 165, 156, 0.34)";
  const lines = [
    "const gate = await onyx.gate({",
    "  repository: 'github.com/acme/app',",
    "  base_sha: '4f2c9a1',",
    "  head_sha: '9b8e7d2',",
    "});",
    "",
    "finding scanner='semgrep'",
    "rule='python.lang.security.audit'",
    "file='app/auth.py:42'",
    "cwe='CWE-89' severity='high'",
  ];
  lines.forEach((line, index) => ctx.fillText(line, 90, 170 + index * 66));
  const nodes = [
    { x: 740, y: 230, color: "#d3a747", label: "MEDIUM" },
    { x: 820, y: 520, color: "#d06f66", label: "HIGH" },
    { x: 690, y: 790, color: "#5daf78", label: "LOW" },
  ];
  for (const node of nodes) {
    ctx.beginPath();
    ctx.arc(node.x, node.y, 18, 0, Math.PI * 2);
    ctx.fillStyle = node.color;
    ctx.fill();
    ctx.font = "18px monospace";
    ctx.fillStyle = "rgba(244, 241, 234, 0.7)";
    ctx.fillText(node.label, node.x + 34, node.y + 7);
  }
  const texture = new THREE.CanvasTexture(canvas);
  texture.colorSpace = THREE.SRGBColorSpace;
  return texture;
}

function makeSerialTexture() {
  const canvas = document.createElement("canvas");
  canvas.width = 512;
  canvas.height = 128;
  const ctx = canvas.getContext("2d");
  ctx.clearRect(0, 0, 512, 128);
  ctx.font = "600 44px monospace";
  ctx.fillStyle = "#d3a747";
  ctx.textAlign = "center";
  ctx.textBaseline = "middle";
  ctx.fillText("ONYX / 001", 256, 64);
  const texture = new THREE.CanvasTexture(canvas);
  texture.colorSpace = THREE.SRGBColorSpace;
  return texture;
}

function createBladeGeometry(holeRadius) {
  const shape = new THREE.Shape();
  shape.absarc(0, 0, 1.28, 0, Math.PI * 2, false);
  const hole = new THREE.Path();
  for (let index = 0; index < 9; index += 1) {
    const angle = (index / 9) * Math.PI * 2 + Math.PI / 9;
    const x = Math.cos(angle) * holeRadius;
    const y = Math.sin(angle) * holeRadius;
    if (index === 0) hole.moveTo(x, y);
    else hole.lineTo(x, y);
  }
  hole.closePath();
  shape.holes.push(hole);
  return new THREE.ShapeGeometry(shape, 64);
}

function createBladeEdge(holeRadius) {
  const points = [];
  for (let index = 0; index < 9; index += 1) {
    const angle = (index / 9) * Math.PI * 2 + Math.PI / 9;
    points.push(
      new THREE.Vector3(Math.cos(angle) * holeRadius, Math.sin(angle) * holeRadius, 0.21)
    );
  }
  points.push(points[0].clone());
  return new THREE.BufferGeometry().setFromPoints(points);
}

export function createApertureScene({ preserveDrawingBuffer = false, onError } = {}) {
  let renderer = null;
  let scene = null;
  let camera = null;
  let container = null;
  let assembly = null;
  let ringGroup = null;
  let bladeMesh = null;
  let bladeEdge = null;
  let bladeMaterial = null;
  let edgeMaterial = null;
  let signalMaterial = null;
  let glassMaterial = null;
  let backgroundTexture = null;
  let signalTexture = null;
  let serialTexture = null;
  let environmentTexture = null;
  let frameId = null;
  let paused = false;
  let disposed = false;
  let failed = false;
  const current = { ...DEFAULT_STATE };
  const target = { ...DEFAULT_STATE };
  const disposables = [];

  const disposeObject = (object) => {
    object?.geometry?.dispose?.();
    const materials = Array.isArray(object?.material) ? object.material : [object?.material];
    materials.filter(Boolean).forEach((material) => {
      Object.values(material).forEach((value) => {
        if (value?.isTexture) value.dispose();
      });
      material.dispose?.();
    });
  };

  const fail = (error) => {
    if (failed) return;
    failed = true;
    onError?.(error);
  };

  const updateVisual = (state) => {
    if (!bladeMesh || !bladeEdge) return;
    const holeRadius = 0.24 + clamp01(state.openness) * 0.82;
    bladeMesh.geometry.dispose();
    bladeMesh.geometry = createBladeGeometry(holeRadius);
    bladeEdge.geometry.dispose();
    bladeEdge.geometry = createBladeEdge(holeRadius);
    if (signalMaterial) signalMaterial.opacity = 0.22 + clamp01(state.codeVisibility) * 0.78;
    if (glassMaterial) glassMaterial.opacity = 0.08 + clamp01(state.focus) * 0.08;
    if (ringGroup) ringGroup.rotation.z = -state.ringTurns * Math.PI * 2;
    if (assembly) {
      assembly.rotation.x = -0.08 + state.tiltX * 0.035;
      assembly.rotation.y = -0.24 + state.sweep * 0.06 + state.tiltY * 0.035;
      assembly.rotation.z = state.seal * 0.018;
    }
  };

  const tick = () => {
    frameId = null;
    if (paused || disposed) return;
    const keys = [
      "openness",
      "focus",
      "sweep",
      "ringTurns",
      "seal",
      "codeVisibility",
      "nodeIntensity",
      "tiltX",
      "tiltY",
    ];
    let moving = false;
    for (const key of keys) {
      const next = lerp(current[key], target[key], 0.14);
      if (Math.abs(next - target[key]) > 0.0005) moving = true;
      current[key] = next;
    }
    current.stageIndex = target.stageIndex;
    current.stage = target.stage;
    updateVisual(current);
    renderer?.render(scene, camera);
    if (moving) frameId = requestAnimationFrame(tick);
  };

  const requestRender = () => {
    if (paused || disposed || frameId !== null) return;
    frameId = requestAnimationFrame(tick);
  };

  const resize = () => {
    if (!renderer || !container) return;
    const width = Math.max(1, container.clientWidth || 1);
    const height = Math.max(1, container.clientHeight || width);
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 1.5));
    renderer.setSize(width, height, false);
    camera.aspect = width / height;
    camera.updateProjectionMatrix();
    renderer.render(scene, camera);
  };

  const mount = (node) => {
    if (disposed) throw new Error("Aperture scene is disposed");
    container = node;
    try {
      renderer = new THREE.WebGLRenderer({
        antialias: true,
        alpha: true,
        powerPreference: "high-performance",
        preserveDrawingBuffer,
      });
      renderer.setClearColor(BG, 1);
      renderer.toneMapping = THREE.ACESFilmicToneMapping;
      renderer.toneMappingExposure = 1.05;
      renderer.outputColorSpace = THREE.SRGBColorSpace;
      renderer.domElement.style.display = "block";
      renderer.domElement.style.width = "100%";
      renderer.domElement.style.height = "100%";
      container.appendChild(renderer.domElement);
      renderer.domElement.addEventListener("webglcontextlost", (event) => {
        event.preventDefault();
        fail(new Error("WebGL context lost"));
      });

      scene = new THREE.Scene();
      scene.background = new THREE.Color(BG);
      scene.fog = new THREE.Fog(BG, 7, 14);
      camera = new THREE.PerspectiveCamera(36, 1, 0.1, 100);
      camera.position.set(0, 0.15, 5.7);
      camera.lookAt(0, 0, 0);

      backgroundTexture = makeGradientTexture();
      const background = new THREE.Mesh(
        new THREE.PlaneGeometry(10, 10),
        new THREE.MeshBasicMaterial({ map: backgroundTexture, depthWrite: false })
      );
      background.position.z = -1.6;
      scene.add(background);

      assembly = new THREE.Group();
      scene.add(assembly);

      const barrel = new THREE.Mesh(
        new THREE.CylinderGeometry(1.78, 1.9, 0.56, 128, 1, true),
        new THREE.MeshStandardMaterial({
          color: 0x141618,
          metalness: 0.88,
          roughness: 0.36,
          envMapIntensity: 1.1,
        })
      );
      barrel.rotation.x = Math.PI / 2;
      assembly.add(barrel);

      ringGroup = new THREE.Group();
      ringGroup.position.z = 0.3;
      assembly.add(ringGroup);

      const brassRing = new THREE.Mesh(
        new THREE.TorusGeometry(1.58, 0.11, 24, 160),
        new THREE.MeshStandardMaterial({
          color: BRASS,
          metalness: 0.92,
          roughness: 0.28,
          envMapIntensity: 1.3,
        })
      );
      ringGroup.add(brassRing);

      const innerRing = new THREE.Mesh(
        new THREE.TorusGeometry(1.3, 0.055, 20, 160),
        new THREE.MeshStandardMaterial({ color: 0x3a3d3f, metalness: 0.8, roughness: 0.32 })
      );
      innerRing.position.z = 0.06;
      assembly.add(innerRing);

      const tickGeometry = new THREE.BoxGeometry(0.014, 0.1, 0.02);
      const tickMaterial = new THREE.MeshStandardMaterial({
        color: 0xd9c79c,
        metalness: 0.6,
        roughness: 0.4,
      });
      for (let index = 0; index < 24; index += 1) {
        const angle = (index / 24) * Math.PI * 2;
        const long = index % 6 === 0;
        const tick = new THREE.Mesh(tickGeometry, tickMaterial);
        tick.position.set(Math.cos(angle) * 1.58, Math.sin(angle) * 1.58, 0.39);
        tick.rotation.z = -angle;
        tick.scale.y = long ? 1.35 : 0.65;
        ringGroup.add(tick);
      }

      bladeMaterial = new THREE.MeshStandardMaterial({
        color: GUNMETAL,
        metalness: 0.78,
        roughness: 0.34,
        side: THREE.DoubleSide,
      });
      bladeMesh = new THREE.Mesh(createBladeGeometry(0.24), bladeMaterial);
      bladeMesh.position.z = 0.2;
      assembly.add(bladeMesh);

      edgeMaterial = new THREE.LineBasicMaterial({ color: BRASS, transparent: true, opacity: 0.7 });
      bladeEdge = new THREE.Line(createBladeEdge(0.24), edgeMaterial);
      assembly.add(bladeEdge);

      signalTexture = makeSignalTexture();
      signalMaterial = new THREE.MeshBasicMaterial({
        map: signalTexture,
        transparent: true,
        opacity: 0.22,
        depthWrite: false,
      });
      const signalPlane = new THREE.Mesh(new THREE.PlaneGeometry(2.25, 2.25), signalMaterial);
      signalPlane.position.z = -0.16;
      assembly.add(signalPlane);

      glassMaterial = new THREE.MeshPhysicalMaterial({
        color: 0xffffff,
        metalness: 0,
        roughness: 0.06,
        transparent: true,
        opacity: 0.12,
        clearcoat: 1,
        clearcoatRoughness: 0.08,
        envMapIntensity: 1.4,
        side: THREE.DoubleSide,
        depthWrite: false,
      });
      const glass = new THREE.Mesh(
        new THREE.SphereGeometry(1.31, 64, 32, 0, Math.PI * 2, 0, Math.PI / 2),
        glassMaterial
      );
      glass.rotation.x = Math.PI / 2;
      glass.position.z = 0.14;
      assembly.add(glass);

      serialTexture = makeSerialTexture();
      const serial = new THREE.Mesh(
        new THREE.PlaneGeometry(0.74, 0.185),
        new THREE.MeshBasicMaterial({ map: serialTexture, transparent: true, depthWrite: false })
      );
      serial.position.set(0, -1.48, 0.45);
      assembly.add(serial);

      scene.add(new THREE.AmbientLight(0xffffff, 0.34));
      const key = new THREE.DirectionalLight(0xffd6a0, 3.1);
      key.position.set(-3.5, 4.2, 5);
      scene.add(key);
      const rim = new THREE.DirectionalLight(0xd3a747, 2.2);
      rim.position.set(4, 1.4, 2.4);
      scene.add(rim);
      const fill = new THREE.PointLight(0x719fb4, 0.7, 12);
      fill.position.set(-2.4, -2.4, 3);
      scene.add(fill);

      const environmentScene = new THREE.Scene();
      environmentScene.background = new THREE.Color(BG);
      const envGeometry = new THREE.PlaneGeometry(6, 6);
      const warm = new THREE.Mesh(envGeometry, new THREE.MeshBasicMaterial({ color: 0xffd6a0 }));
      warm.position.set(-4, 4, -3);
      environmentScene.add(warm);
      const cool = new THREE.Mesh(envGeometry, new THREE.MeshBasicMaterial({ color: 0x5b7f92 }));
      cool.position.set(4, -2, -2);
      environmentScene.add(cool);
      const pmrem = new THREE.PMREMGenerator(renderer);
      environmentTexture = pmrem.fromScene(environmentScene, 0.04).texture;
      scene.environment = environmentTexture;
      pmrem.dispose();
      disposeObject(warm);
      disposeObject(cool);
      envGeometry.dispose();

      updateVisual(current);
      resize();
      requestRender();
    } catch (error) {
      fail(error);
    }
  };

  const setState = (state = {}, { immediate = false } = {}) => {
    Object.assign(target, DEFAULT_STATE, state);
    if (immediate) Object.assign(current, target);
    updateVisual(current);
    requestRender();
  };

  const pause = () => {
    paused = true;
    if (frameId !== null) cancelAnimationFrame(frameId);
    frameId = null;
  };

  const resume = () => {
    if (paused) paused = false;
    requestRender();
  };

  const renderNow = () => {
    if (renderer && scene && camera) {
      updateVisual(current);
      renderer.render(scene, camera);
    }
  };

  const capture = () => {
    renderNow();
    return renderer?.domElement?.toDataURL("image/webp", 0.9) ?? "";
  };

  const dispose = () => {
    if (disposed) return;
    disposed = true;
    pause();
    scene?.traverse(disposeObject);
    [backgroundTexture, signalTexture, serialTexture, environmentTexture].forEach((texture) =>
      texture?.dispose?.()
    );
    renderer?.dispose();
    renderer?.domElement?.remove?.();
    renderer = null;
    scene = null;
    camera = null;
    container = null;
    assembly = null;
    ringGroup = null;
    bladeMesh = null;
    bladeEdge = null;
    bladeMaterial = null;
    edgeMaterial = null;
    signalMaterial = null;
    glassMaterial = null;
    disposables.length = 0;
  };

  return { mount, setState, resize, pause, resume, renderNow, capture, dispose };
}
