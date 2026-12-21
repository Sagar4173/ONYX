import { useNavigate } from "react-router-dom";
import { pricingPlans } from "../landingPageData";
import { SectionIntro } from "../primitives";

const PricingSection = ({ id }) => {
  const navigate = useNavigate();

  const handleAction = (action) => {
    if (action === "register") {
      navigate("/register");
      return;
    }
    if (action === "docs") {
      navigate("/documentation");
      return;
    }
    if (action === "github") {
      window.open("https://github.com/Sagar4173/ONYX", "_blank", "noopener,noreferrer");
    }
  };

  return (
    <section
      id={id || "pricing"}
      aria-labelledby="pricing-title"
      className="border-b border-[var(--onyx-line)] py-24 md:py-32"
    >
      <div className="mx-auto max-w-[1320px] px-6">
        <SectionIntro
          eyebrow="PRICING"
          title="Free to use. No paid tiers."
          titleId="pricing-title"
          intro="ONYX has no paid plans, trials, checkout, or billing. The hosted instance is free to use, and self-hosting costs only your own infrastructure and provider usage."
          meta="Three ways to run the same software"
        />

        <div className="mt-12 border-t border-[var(--onyx-line-strong)]">
          {pricingPlans.map((plan, index) => (
            <article
              key={plan.name}
              className="grid gap-6 border-b border-[var(--onyx-line)] py-8 md:grid-cols-[0.9fr_1.2fr_0.5fr] md:gap-10"
            >
              <div>
                <p className="font-mono text-[9px] uppercase tracking-[0.14em] text-[var(--onyx-fog)]">
                  PLAN {String(index + 1).padStart(2, "0")}
                  {plan.popular ? " / PUBLIC INSTANCE" : ""}
                </p>
                <h3 className="mt-3 font-display text-3xl tracking-tight text-[var(--onyx-bone)]">
                  {plan.name}
                </h3>
                <p className="mt-1 font-mono text-[10px] uppercase tracking-[0.12em] text-[var(--onyx-brass)]">
                  {plan.period}
                </p>
                <p className="mt-4 text-sm leading-relaxed text-[var(--onyx-fog)]">
                  {plan.description}
                </p>
              </div>

              <div className="flex flex-col justify-between gap-5">
                <p className="font-display text-5xl leading-none tracking-tight text-[var(--onyx-bone)]">
                  {plan.price}
                </p>
                <ul className="grid gap-2 sm:grid-cols-2 md:grid-cols-1">
                  {plan.features.map((feature) => (
                    <li
                      key={feature}
                      className="flex items-start gap-2 text-xs leading-relaxed text-[var(--onyx-fog)]"
                    >
                      <span
                        aria-hidden="true"
                        className="mt-2 h-px w-3 flex-shrink-0 bg-[var(--onyx-brass)]"
                      />
                      {feature}
                    </li>
                  ))}
                </ul>
              </div>

              <div className="flex items-start md:justify-end">
                <button
                  type="button"
                  onClick={() => handleAction(plan.action)}
                  className="inline-flex min-h-[44px] items-center justify-center rounded-onyx border border-[var(--onyx-line-strong)] px-4 text-sm font-medium text-[var(--onyx-bone)] transition-colors hover:border-[var(--onyx-brass)]"
                >
                  {plan.cta}
                </button>
              </div>
            </article>
          ))}
        </div>
      </div>
    </section>
  );
};

export default PricingSection;
