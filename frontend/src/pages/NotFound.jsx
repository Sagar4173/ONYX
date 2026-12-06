/**
 * NotFound Page - 404 Error Page
 * Professional error handling for unmatched routes
 */

import { motion } from "framer-motion";
import { Link } from "react-router-dom";
import { HomeIcon, ExclamationTriangleIcon, ArrowLeftIcon } from "@heroicons/react/24/outline";
import { PageContainer } from "../layouts";

const NotFound = () => {
  const quickLinks = [
    { to: "/projects", label: "Projects" },
    { to: "/reports", label: "Reports" },
    { to: "/analytics", label: "Analytics" },
    { to: "/settings", label: "Settings" },
  ];

  return (
    <PageContainer>
      <motion.div
        initial={{ opacity: 0, y: 20 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.4, ease: "easeOut" }}
        className="flex min-h-[70vh] items-center justify-center"
      >
        <motion.div
          initial="hidden"
          animate="visible"
          variants={{
            visible: { transition: { staggerChildren: 0.08 } },
          }}
          className="mx-auto max-w-md text-center"
        >
          <motion.div
            variants={{
              hidden: { opacity: 0, scale: 0.8 },
              visible: { opacity: 1, scale: 1 },
            }}
            className="relative mb-8"
          >
            <div className="relative inline-flex rounded-onyx border border-red-500/20 bg-red-500/5 p-6">
              <ExclamationTriangleIcon className="h-16 w-16 text-red-300" />
            </div>
          </motion.div>

          <motion.h1
            variants={{
              hidden: { opacity: 0, y: 10 },
              visible: { opacity: 1, y: 0 },
            }}
            className="mb-4 font-display text-7xl leading-none text-white sm:text-8xl"
          >
            404
          </motion.h1>

          <motion.h2
            variants={{
              hidden: { opacity: 0, y: 10 },
              visible: { opacity: 1, y: 0 },
            }}
            className="mb-3 font-display text-2xl tracking-tight text-white sm:text-3xl"
          >
            Page Not Found
          </motion.h2>

          <motion.p
            variants={{
              hidden: { opacity: 0, y: 10 },
              visible: { opacity: 1, y: 0 },
            }}
            className="mb-8 leading-relaxed text-gray-400"
          >
            The page you're looking for doesn't exist or has been moved. Let's get you back on
            track.
          </motion.p>

          <motion.div
            variants={{
              hidden: { opacity: 0, y: 10 },
              visible: { opacity: 1, y: 0 },
            }}
            className="flex flex-col items-center justify-center gap-4 sm:flex-row"
          >
            <Link
              to="/"
              className="inline-flex items-center gap-2 rounded-onyx bg-brass-400 px-6 py-3 font-semibold text-gray-950 transition-colors hover:bg-brass-300"
            >
              <HomeIcon className="h-5 w-5" />
              Go to Dashboard
            </Link>
            <button
              onClick={() => window.history.back()}
              className="inline-flex items-center gap-2 rounded-onyx border border-gray-800 bg-[#0b0c0d] px-6 py-3 font-medium text-gray-300 transition-colors hover:border-gray-700 hover:text-white"
            >
              <ArrowLeftIcon className="h-5 w-5" />
              Go Back
            </button>
          </motion.div>

          <motion.div
            variants={{
              hidden: { opacity: 0 },
              visible: { opacity: 1 },
            }}
            className="mt-12 border-t border-gray-800/70 pt-8"
          >
            <p className="mb-4 font-mono text-[10px] uppercase tracking-eyebrow text-gray-500">
              Quick Links
            </p>
            <div className="flex flex-wrap justify-center gap-4">
              {quickLinks.map((link) => (
                <Link
                  key={link.to}
                  to={link.to}
                  className="text-sm text-gray-400 transition-colors hover:text-brass-300"
                >
                  {link.label}
                </Link>
              ))}
            </div>
          </motion.div>
        </motion.div>
      </motion.div>
    </PageContainer>
  );
};

export default NotFound;
