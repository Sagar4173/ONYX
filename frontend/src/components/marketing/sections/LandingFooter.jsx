import { Link } from "react-router-dom";
import { OnyxLockup } from "../../common";

const footerLinks = {
  Product: [
    { name: "The Lens", to: "/#lens" },
    { name: "Product", to: "/#product" },
    { name: "Field Manual", to: "/#field-manual" },
    { name: "Coverage", to: "/#coverage" },
    { name: "Pricing", to: "/#pricing" },
  ],
  Resources: [
    { name: "Documentation", to: "/documentation" },
    { name: "Local scan", to: "/documentation#local-scan" },
    { name: "MCP", to: "/documentation#mcp" },
    { name: "Status", to: "/status" },
  ],
  Legal: [
    { name: "Terms", to: "/terms" },
    { name: "Privacy", to: "/privacy" },
    { name: "Data Policy", to: "/legal" },
    { name: "Contact", to: "/contact" },
  ],
};

const LandingFooter = () => (
  <footer className="landing-footer border-t border-[var(--onyx-line)]">
    <div className="mx-auto max-w-[1320px] px-6 py-16">
      <div className="grid gap-12 md:grid-cols-4">
        <div>
          <Link
            to="/"
            aria-label="ONYX home"
            className="inline-flex min-h-[44px] items-center text-[var(--onyx-bone)]"
          >
            <OnyxLockup size={36} tagline={false} />
          </Link>
          <p className="mt-4 max-w-xs text-[13px] leading-relaxed text-[var(--onyx-fog)]">
            Security intelligence with its evidence attached.
          </p>
          <a
            href="https://github.com/Sagar4173/ONYX"
            target="_blank"
            rel="noopener noreferrer"
            className="mt-4 inline-flex min-h-[44px] items-center text-[11px] uppercase tracking-[0.12em] text-[var(--onyx-fog)] transition-colors hover:text-[var(--onyx-brass)]"
          >
            GitHub repository
          </a>
        </div>

        {Object.entries(footerLinks).map(([title, links]) => (
          <div key={title}>
            <h3 className="font-mono text-[9px] uppercase tracking-[0.14em] text-[var(--onyx-fog)]">
              {title}
            </h3>
            <ul className="mt-3">
              {links.map((item) => (
                <li key={item.name}>
                  <Link
                    to={item.to}
                    className="inline-flex min-h-[44px] items-center text-[13px] text-[var(--onyx-fog)] transition-colors hover:text-[var(--onyx-bone)]"
                  >
                    {item.name}
                  </Link>
                </li>
              ))}
            </ul>
          </div>
        ))}
      </div>

      <div className="mt-12 flex flex-col items-start justify-between gap-4 border-t border-[var(--onyx-line)] pt-6 sm:flex-row sm:items-center">
        <p className="font-mono text-[10px] uppercase tracking-[0.1em] text-[var(--onyx-fog)]">
          © {new Date().getFullYear()} ONYX Security Intelligence
        </p>
        <div className="flex gap-5">
          <Link
            to="/terms"
            className="inline-flex min-h-[44px] items-center text-[11px] text-[var(--onyx-fog)] hover:text-[var(--onyx-bone)]"
          >
            Terms
          </Link>
          <Link
            to="/privacy"
            className="inline-flex min-h-[44px] items-center text-[11px] text-[var(--onyx-fog)] hover:text-[var(--onyx-bone)]"
          >
            Privacy
          </Link>
          <Link
            to="/documentation"
            className="inline-flex min-h-[44px] items-center text-[11px] text-[var(--onyx-fog)] hover:text-[var(--onyx-bone)]"
          >
            Docs
          </Link>
        </div>
      </div>
    </div>
  </footer>
);

export default LandingFooter;
