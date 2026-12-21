import { productPlates } from "../landingContent";
import { ProductPlate, SectionIntro } from "../primitives";
import { EvidencePlate, GatePlate, MechanicsPlate, SourcePlate } from "./ProductVisuals";

const PLATE_COMPONENTS = {
  source: SourcePlate,
  evidence: EvidencePlate,
  gate: GatePlate,
  mechanics: MechanicsPlate,
};

const ProductProofSection = () => (
  <section
    id="product"
    aria-labelledby="product-title"
    className="border-b border-[var(--onyx-line)] py-24 md:py-32"
  >
    <div className="mx-auto max-w-[1320px] px-6">
      <SectionIntro
        eyebrow="INSIDE ONYX"
        title="Built like an instrument."
        titleId="product-title"
        intro="Real product surfaces, not concept screens."
        meta="Illustrative product views · sample data"
      />

      <div className="mt-16 space-y-20">
        {productPlates.map((plate, index) => {
          const Visual = PLATE_COMPONENTS[plate.type] ?? SourcePlate;
          return (
            <article key={plate.id} className="grid gap-8 lg:grid-cols-2 lg:items-center lg:gap-14">
              <div className={index % 2 === 1 ? "lg:order-2" : undefined}>
                <ProductPlate
                  label={`PLATE ${plate.index} / ${plate.eyebrow.toUpperCase()}`}
                  caption={plate.title}
                >
                  <Visual />
                </ProductPlate>
              </div>
              <div className={index % 2 === 1 ? "lg:order-1" : undefined}>
                <p className="font-mono text-[10px] uppercase tracking-[0.16em] text-[var(--onyx-brass)]">
                  {plate.index} / {plate.eyebrow}
                </p>
                <h3 className="mt-4 max-w-[24ch] font-display text-3xl leading-[1.02] tracking-tight text-[var(--onyx-bone)] md:text-4xl">
                  {plate.title}
                </h3>
                <p className="mt-4 max-w-[58ch] text-sm leading-relaxed text-[var(--onyx-fog)] md:text-[15px]">
                  {plate.copy}
                </p>
              </div>
            </article>
          );
        })}
      </div>
    </div>
  </section>
);

export default ProductProofSection;
