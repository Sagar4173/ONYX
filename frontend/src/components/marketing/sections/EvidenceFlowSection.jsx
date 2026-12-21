import { useEffect, useRef, useState } from "react";
import { apertureActs } from "../landingContent";
import { getApertureState } from "../aperture/apertureState";
import { canUseAperture, probeWebGL2 } from "../aperture/capability";
import ApertureCanvas from "../aperture/ApertureCanvas";
import ApertureStill from "../aperture/ApertureStill";
import { InstrumentFrame, ProductPlate, SectionIntro } from "../primitives";
import { EvidencePlate, GatePlate, ScanPlate, SourcePlate } from "./ProductVisuals";

const ACTS = ["Signal", "Scan", "Evidence", "Gate"];
const PLATE_LABELS = ["SOURCE", "SCAN", "EVIDENCE", "GATE"];
const PLATE_COMPONENTS = {
  source: SourcePlate,
  scan: ScanPlate,
  evidence: EvidencePlate,
  gate: GatePlate,
};

const actPlate = (plate, index, compact = false) => {
  const Visual = PLATE_COMPONENTS[plate] ?? SourcePlate;
  return (
    <ProductPlate
      compact={compact}
      label={`PLATE ${String(index + 1).padStart(2, "0")} / ${PLATE_LABELS[index]}`}
    >
      <Visual />
    </ProductPlate>
  );
};

const EvidenceFlowSection = ({ probe = probeWebGL2, loadScene }) => {
  const scrollRef = useRef(null);
  const sceneApiRef = useRef(null);
  const stateRef = useRef(getApertureState(0));
  const stageRef = useRef(0);
  const progressRef = useRef(0);
  const [sticky, setSticky] = useState(false);
  const [activeIndex, setActiveIndex] = useState(0);

  useEffect(() => {
    const update = () => {
      const reduced = window.matchMedia?.("(prefers-reduced-motion: reduce)")?.matches ?? false;
      const base = canUseAperture({
        width: window.innerWidth,
        height: window.innerHeight,
        reducedMotion: reduced,
        webgl2: true,
      });
      setSticky(base && Boolean(probe()));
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
    if (!sticky) return undefined;
    const node = scrollRef.current;
    if (!node) return undefined;
    let frame = 0;
    const update = () => {
      frame = 0;
      const rect = node.getBoundingClientRect();
      const travel = Math.max(1, rect.height - window.innerHeight);
      const progress = Math.min(1, Math.max(0, -rect.top / travel));
      progressRef.current = progress;
      const next = getApertureState(progress);
      stateRef.current = next;
      sceneApiRef.current?.setState(next);
      if (next.stageIndex !== stageRef.current) {
        stageRef.current = next.stageIndex;
        setActiveIndex(next.stageIndex);
      }
    };
    const onScroll = () => {
      if (!frame) frame = requestAnimationFrame(update);
    };
    update();
    window.addEventListener("scroll", onScroll, { passive: true });
    window.addEventListener("resize", onScroll);
    return () => {
      if (frame) cancelAnimationFrame(frame);
      window.removeEventListener("scroll", onScroll);
      window.removeEventListener("resize", onScroll);
    };
  }, [sticky]);

  const selectStage = (index) => {
    const reduced = window.matchMedia?.("(prefers-reduced-motion: reduce)")?.matches ?? false;
    setActiveIndex(index);
    stageRef.current = index;
    if (!sticky) {
      stateRef.current = getApertureState(index / 4, { stacked: true });
      sceneApiRef.current?.setState(stateRef.current, { immediate: true });
      return;
    }
    const node = scrollRef.current;
    if (!node) return;
    const rect = node.getBoundingClientRect();
    const travel = Math.max(1, rect.height - window.innerHeight);
    const progress = index === 0 ? 0 : index / 4 + 0.02;
    window.scrollTo({
      top: window.scrollY + rect.top + travel * progress,
      behavior: reduced ? "auto" : "smooth",
    });
  };

  return (
    <section id="lens" aria-labelledby="lens-title" className="border-b border-[var(--onyx-line)]">
      <div className="mx-auto max-w-[1320px] px-6 pt-24 md:pt-32">
        <SectionIntro
          eyebrow="THE APERTURE"
          title="From raw code to sealed evidence."
          titleId="lens-title"
          intro="Follow one change from source to a gated merge."
          meta="One lens. Four states. No scroll hijacking."
        />
      </div>

      {sticky ? (
        <div ref={scrollRef} className="relative mt-12 h-[400vh]">
          <div className="sticky top-[72px] flex h-[calc(100vh-72px)] items-center overflow-hidden">
            <div className="mx-auto grid h-full w-full max-w-[1320px] grid-rows-1 gap-6 px-6 py-5 lg:grid-cols-[minmax(0,0.86fr)_minmax(0,1.08fr)_minmax(0,0.86fr)] lg:gap-7">
              <div className="flex min-h-0 min-w-0 flex-col justify-center">
                <div className="grid">
                  {apertureActs.map((act, index) => (
                    <article
                      key={act.id}
                      style={{ gridArea: "1 / 1" }}
                      className={`transition-opacity duration-300 ${
                        activeIndex === index ? "opacity-100" : "pointer-events-none opacity-0"
                      }`}
                    >
                      <p className="font-mono text-[10px] uppercase tracking-[0.18em] text-[var(--onyx-brass)]">
                        ACT {act.index} / {act.stage}
                      </p>
                      <h3 className="mt-4 max-w-[20ch] font-display text-[clamp(2rem,3vw,3.1rem)] leading-[0.98] tracking-tight text-[var(--onyx-bone)]">
                        {act.title}
                      </h3>
                      <p className="mt-4 max-w-[52ch] text-sm leading-relaxed text-[var(--onyx-fog)] md:text-[15px]">
                        {act.copy}
                      </p>
                    </article>
                  ))}
                </div>

                <ol className="mt-6 flex flex-wrap gap-2" aria-label="Aperture stages">
                  {apertureActs.map((act, index) => (
                    <li key={act.id}>
                      <button
                        type="button"
                        onClick={() => selectStage(index)}
                        aria-label={`${act.index} ${ACTS[index]}`}
                        aria-current={activeIndex === index ? "step" : undefined}
                        className={`inline-flex min-h-[44px] items-center gap-2 rounded-onyx border px-3 font-mono text-[10px] uppercase tracking-[0.12em] transition-colors ${
                          activeIndex === index
                            ? "border-[var(--onyx-brass)] bg-[var(--onyx-brass-soft)] text-[var(--onyx-bone)]"
                            : "border-[var(--onyx-line-strong)] text-[var(--onyx-fog)] hover:border-[var(--onyx-brass)] hover:text-[var(--onyx-bone)]"
                        }`}
                      >
                        <span>{act.index}</span>
                        {ACTS[index]}
                      </button>
                    </li>
                  ))}
                </ol>

                <p className="mt-3 font-mono text-[10px] uppercase tracking-[0.14em] text-[var(--onyx-fog)]">
                  APERTURE / {ACTS[activeIndex].toUpperCase()}
                </p>
              </div>

              <div className="flex min-h-0 min-w-0 items-center justify-center [container-type:size]">
                <div className="aperture-stage-fit">
                  <InstrumentFrame label="ONYX / APERTURE / LIVE">
                    <ApertureCanvas
                      stage={apertureActs[activeIndex].id}
                      stateRef={stateRef}
                      sceneApiRef={sceneApiRef}
                      loadScene={loadScene}
                    />
                  </InstrumentFrame>
                </div>
              </div>

              <div className="flex min-h-0 min-w-0 flex-col justify-center">
                {actPlate(apertureActs[activeIndex].plate, activeIndex, true)}
              </div>
            </div>
          </div>
        </div>
      ) : (
        <div className="mx-auto max-w-[1320px] space-y-16 px-6 py-16 md:py-24">
          {apertureActs.map((act, index) => (
            <article key={act.id} className="grid gap-8 lg:grid-cols-[0.9fr_1.1fr] lg:items-start">
              <div>
                <p className="font-mono text-[10px] uppercase tracking-[0.18em] text-[var(--onyx-brass)]">
                  ACT {act.index} / {act.stage}
                </p>
                <h3 className="mt-4 max-w-[20ch] font-display text-3xl leading-[1] tracking-tight text-[var(--onyx-bone)] md:text-4xl">
                  {act.title}
                </h3>
                <p className="mt-4 max-w-[54ch] text-sm leading-relaxed text-[var(--onyx-fog)] md:text-[15px]">
                  {act.copy}
                </p>
              </div>
              <div>
                <InstrumentFrame label={`ONYX / APERTURE / ${act.index}`}>
                  <ApertureStill stage={act.id} alt={act.stillAlt} />
                </InstrumentFrame>
                <div className="mt-4">{actPlate(act.plate, index)}</div>
              </div>
            </article>
          ))}
        </div>
      )}
    </section>
  );
};

export default EvidenceFlowSection;
