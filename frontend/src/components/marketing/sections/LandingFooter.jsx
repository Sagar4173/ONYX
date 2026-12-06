import { motion } from "framer-motion";
import { Link, useNavigate } from "react-router-dom";
import { OnyxLogo } from "../../common";

const socialLinks = [
  { name: "GitHub", href: "https://github.com/Sagar4173/ONYX" },
  { name: "X", href: "https://x.com" },
  { name: "LinkedIn", href: "https://linkedin.com" },
  { name: "Discord", href: "https://discord.gg" },
];

const footerLinks = {
  Product: [
    { name: "Features", href: "/#features" },
    { name: "Pricing", href: "/#pricing" },
    { name: "Integrations", href: "/#integrations" },
    { name: "Changelog", href: "/#changelog" },
    { name: "Documentation", href: "/docs" },
  ],
  Resources: [
    { name: "Documentation", href: "/docs" },
    { name: "API Reference", href: "/docs" },
    { name: "Security Blog", href: "/#blog" },
    { name: "Community", href: "/#community" },
    { name: "Support", href: "/#contact" },
  ],
  Company: [
    { name: "About", href: "/about" },
    { name: "Terms", href: "/terms" },
    { name: "Privacy", href: "/privacy" },
    { name: "Contact", href: "/#contact" },
    { name: "Status", href: "/#status" },
  ],
};

const LandingFooter = () => {
  const navigate = useNavigate();

  const handleClick = (item) => {
    if (item.href?.startsWith("/")) {
      if (item.href.startsWith("/#")) {
        // Anchor link on landing page
        const el = document.getElementById(item.href.slice(2));
        if (el) {
          el.scrollIntoView({ behavior: "smooth" });
        } else {
          // Navigate to landing page first, then scroll
          navigate("/");
          setTimeout(() => {
            const targetEl = document.getElementById(item.href.slice(2));
            if (targetEl) targetEl.scrollIntoView({ behavior: "smooth" });
          }, 100);
        }
      } else {
        navigate(item.href);
      }
    } else if (item.href) {
      // External link
      window.open(item.href, "_blank", "noopener,noreferrer");
    }
  };

  return (
    <motion.footer
      initial={{ opacity: 0 }}
      animate={{ opacity: 1 }}
      transition={{ duration: 0.3 }}
      className="border-t border-gray-800/80"
    >
      <div className="mx-auto max-w-7xl px-6 py-16">
        <div className="mb-14 grid gap-12 md:grid-cols-4">
          <div>
            <Link
              to="/"
              className="mb-5 inline-flex items-center gap-3 focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400"
            >
              <OnyxLogo className="h-7 w-7" />
              <span className="font-display text-2xl leading-none tracking-wide text-white">
                ONYX
              </span>
            </Link>
            <p className="mb-6 max-w-xs text-[13px] leading-relaxed text-gray-500">
              Security intelligence for teams who need evidence, not noise. Ten specialized
              scanners, one consistent record.
            </p>
            <div className="flex flex-wrap gap-x-5 gap-y-2">
              {socialLinks.map((link) => (
                <a
                  key={link.name}
                  href={link.href}
                  aria-label={link.name}
                  className="text-[11px] text-gray-600 transition-colors hover:text-brass-300 focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400"
                >
                  {link.name}
                </a>
              ))}
            </div>
          </div>

          {Object.entries(footerLinks).map(([title, links]) => (
            <div key={title}>
              <h4 className="mb-4 font-mono text-[9px] uppercase tracking-eyebrow text-gray-500">
                {title}
              </h4>
              <ul className="space-y-2.5">
                {links.map((item) => (
                  <li key={item.name}>
                    {item.href?.startsWith("/") ? (
                      <Link
                        to={item.href}
                        onClick={(e) => {
                          if (item.href.startsWith("/#")) {
                            e.preventDefault();
                            handleClick(item);
                          }
                        }}
                        className="text-[13px] text-gray-500 transition-colors hover:text-gray-200 focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400"
                      >
                        {item.name}
                      </Link>
                    ) : (
                      <a
                        href={item.href}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="text-[13px] text-gray-500 transition-colors hover:text-gray-200 focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400"
                      >
                        {item.name}
                      </a>
                    )}
                  </li>
                ))}
              </ul>
            </div>
          ))}
        </div>

        <div className="flex flex-col items-start justify-between gap-4 border-t border-gray-800/80 pt-6 sm:flex-row sm:items-center">
          <p className="font-mono text-[10px] uppercase tracking-[0.1em] text-gray-600">
            © {new Date().getFullYear()} ONYX Security Intelligence
          </p>
          <div className="flex gap-6">
            <Link
              to="/terms"
              className="text-[11px] text-gray-600 transition-colors hover:text-gray-300"
            >
              Terms
            </Link>
            <Link
              to="/privacy"
              className="text-[11px] text-gray-600 transition-colors hover:text-gray-300"
            >
              Privacy
            </Link>
            <Link
              to="/docs"
              className="text-[11px] text-gray-600 transition-colors hover:text-gray-300"
            >
              Docs
            </Link>
            <span className="font-mono text-[10px] text-gray-700">v1.0.0</span>
          </div>
        </div>
      </div>
    </motion.footer>
  );
};

export default LandingFooter;
