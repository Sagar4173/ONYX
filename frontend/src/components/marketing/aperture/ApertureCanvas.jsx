import { useCallback, useEffect, useRef, useState } from "react";
import ApertureStill from "./ApertureStill";
import { canUseAperture, probeWebGL2 } from "./capability";
import { getApertureState } from "./apertureState";

const loadApertureScene = () => import("./apertureScene");

const ApertureCanvas = ({
  stage = "signal",
  stateRef,
  sceneApiRef,
  className = "",
  loadScene = loadApertureScene,
  probe = probeWebGL2,
}) => {
  const containerRef = useRef(null);
  const sceneRef = useRef(null);
  const loadingRef = useRef(false);
  const failedRef = useRef(false);
  const mountedRef = useRef(true);
  const [mode, setMode] = useState("still");
  const [eligible, setEligible] = useState(false);
  const [visible, setVisible] = useState(false);
  const [documentVisible, setDocumentVisible] = useState(true);

  const releaseScene = useCallback(() => {
    sceneRef.current?.dispose?.();
    sceneRef.current = null;
    if (sceneApiRef) sceneApiRef.current = null;
  }, [sceneApiRef]);

  const fail = useCallback(() => {
    failedRef.current = true;
    releaseScene();
    if (mountedRef.current) setMode("failed");
  }, [releaseScene]);

  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
      releaseScene();
    };
  }, [releaseScene]);

  useEffect(() => {
    const update = () => {
      const reduced = window.matchMedia?.("(prefers-reduced-motion: reduce)")?.matches ?? false;
      const base = canUseAperture({
        width: window.innerWidth,
        height: window.innerHeight,
        reducedMotion: reduced,
        webgl2: true,
      });
      setEligible(base && Boolean(probe()));
    };
    update();
    window.addEventListener("resize", update);
    const query = window.matchMedia?.("(prefers-reduced-motion: reduce)");
    query?.addEventListener?.("change", update);
    return () => {
      window.removeEventListener("resize", update);
      query?.removeEventListener?.("change", update);
    };
  }, [probe]);

  useEffect(() => {
    if (!eligible) {
      releaseScene();
      if (mountedRef.current) setMode("still");
      return undefined;
    }
    const node = containerRef.current;
    if (!node || typeof IntersectionObserver === "undefined") {
      setVisible(true);
      return undefined;
    }
    const observer = new IntersectionObserver(
      ([entry]) => setVisible(Boolean(entry?.isIntersecting)),
      { rootMargin: "100% 0px" }
    );
    observer.observe(node);
    return () => observer.disconnect();
  }, [eligible, releaseScene]);

  useEffect(() => {
    const onVisibility = () => setDocumentVisible(document.visibilityState !== "hidden");
    document.addEventListener("visibilitychange", onVisibility);
    return () => document.removeEventListener("visibilitychange", onVisibility);
  }, []);

  useEffect(() => {
    if (!eligible || !visible || sceneRef.current || loadingRef.current || failedRef.current) {
      return undefined;
    }
    let cancelled = false;
    loadingRef.current = true;
    setMode("loading");

    const start = async () => {
      try {
        const module = await loadScene();
        if (cancelled || !mountedRef.current) return;
        const scene = module.createApertureScene({ onError: fail });
        scene.mount(containerRef.current);
        if (cancelled || !mountedRef.current) {
          scene.dispose();
          return;
        }
        sceneRef.current = scene;
        if (sceneApiRef) sceneApiRef.current = scene;
        scene.setState(stateRef?.current ?? getApertureState(0), { immediate: true });
        scene.resize();
        setMode("live");
      } catch (error) {
        if (!cancelled) {
          console.warn(
            "ONYX aperture scene unavailable; using committed stills.",
            error?.message ?? error
          );
          fail();
        }
      } finally {
        loadingRef.current = false;
      }
    };

    const idle = window.requestIdleCallback
      ? window.requestIdleCallback(start, { timeout: 1200 })
      : window.setTimeout(start, 200);

    return () => {
      cancelled = true;
      if (window.cancelIdleCallback && typeof idle === "number") {
        window.cancelIdleCallback(idle);
      } else {
        window.clearTimeout(idle);
      }
    };
  }, [eligible, visible, loadScene, stateRef, sceneApiRef, fail]);

  useEffect(() => {
    if (mode !== "live" || !sceneRef.current) return;
    if (visible && documentVisible) sceneRef.current.resume();
    else sceneRef.current.pause();
  }, [mode, visible, documentVisible]);

  useEffect(() => {
    if (mode === "live") sceneRef.current?.resize();
  }, [mode]);

  return (
    <div className={`relative h-full w-full ${className}`}>
      <div
        ref={containerRef}
        aria-hidden="true"
        data-testid="aperture-live"
        className={`absolute inset-0 transition-opacity duration-300 ${
          mode === "live" ? "opacity-100" : "opacity-0"
        }`}
      />
      {mode !== "live" ? <ApertureStill stage={stage} className="absolute inset-0" /> : null}
    </div>
  );
};

export default ApertureCanvas;
