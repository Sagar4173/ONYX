/**
 * Footer — minimal ONYX system footer.
 */
import { Link } from "react-router-dom";
import { OnyxLogo } from "../components/common";

export default function Footer() {
  const currentYear = new Date().getFullYear();

  const footerLinks = [
    { name: "Documentation", href: "/documentation" },
    { name: "Support", href: "mailto:support@ajuna.website" },
  ];

  return (
    <footer className="border-t border-gray-800/80">
      <div className="flex flex-col items-center justify-between gap-4 px-4 py-4 sm:flex-row sm:px-6">
        <div className="flex items-center gap-3">
          <OnyxLogo variant="mini" className="h-4 w-4" />
          <span className="font-mono text-[10px] uppercase tracking-eyebrow text-gray-600">
            ONYX
          </span>
          <span className="h-3 w-px bg-gray-800" aria-hidden="true" />
          <span className="text-[11px] text-gray-600">
            © {currentYear} ONYX Security Intelligence
          </span>
        </div>

        <div className="flex items-center gap-5">
          {footerLinks.map((link) =>
            link.href.startsWith("mailto:") ? (
              <a
                key={link.name}
                href={link.href}
                className="text-[11px] text-gray-500 transition-colors hover:text-gray-200 focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400 rounded-sm"
              >
                {link.name}
              </a>
            ) : (
              <Link
                key={link.name}
                to={link.href}
                className="text-[11px] text-gray-500 transition-colors hover:text-gray-200 focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400 rounded-sm"
              >
                {link.name}
              </Link>
            )
          )}
          <span className="font-mono text-[10px] text-gray-700">v1.0.0</span>
        </div>
      </div>
    </footer>
  );
}
