import { motion } from "framer-motion";
import { Link, useNavigate } from "react-router-dom";
import { OnyxLogo } from "../../common";

const socialLinks = [
  { name: "GitHub", href: "#" },
  { name: "X", href: "#" },
  { name: "LinkedIn", href: "#" },
  { name: "Discord", href: "#" },
];

const footerLinks = {
  Product: [
    { name: "Features", action: "features" },
    { name: "Pricing", action: "pricing" },
    { name: "Integrations", action: "integrations" },
    { name: "Changelog", action: "changelog" },
    { name: "Documentation", href: "/docs" },
  ],
  Resources: [
    { name: "Documentation", href: "/docs" },
    { name: "API Reference", href: "/docs" },
    { name: "Security Blog", href: "#" },
    { name: "Community", href: "#" },
    { name: "Support", href: "#" },
  ],
  Company: [
    { name: "About", href: "/about" },
    { name: "Terms", href: "/terms" },
    { name: "Privacy", href: "/legal" },
    { name: "Contact", href: "#" },
    { name: "Status", href: "#" },
  ],
};

const LandingFooter = () => {
  const navigate = useNavigate();

  const handleClick = (item) => {
    if (item.action) {
      const el = document.getElementById(item.action);
      if (el) el.scrollIntoView({ behavior: "smooth" });
    } else if (item.href?.startsWith("/")) {
      navigate(item.href);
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
                    <button
                      onClick={() => handleClick(item)}
                      className="text-[13px] text-gray-500 transition-colors hover:text-gray-200 focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400"
                    >
                      {item.name}
                    </button>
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
            <a
              href="/terms"
              className="text-[11px] text-gray-600 transition-colors hover:text-gray-300"
            >
              Terms
            </a>
            <a
              href="/legal"
              className="text-[11px] text-gray-600 transition-colors hover:text-gray-300"
            >
              Privacy
            </a>
            <a
              href="/docs"
              className="text-[11px] text-gray-600 transition-colors hover:text-gray-300"
            >
              Docs
            </a>
            <span className="font-mono text-[10px] text-gray-700">v1.0.0</span>
          </div>
        </div>
      </div>
    </motion.footer>
  );
};

export default LandingFooter;
