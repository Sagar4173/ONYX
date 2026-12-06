import { motion } from "framer-motion";

const pageButton =
  "rounded-onyx border border-gray-800/80 bg-[#0b0c0d] px-4 py-2 text-sm text-gray-300 transition-colors hover:border-gray-700 hover:text-white disabled:cursor-not-allowed disabled:opacity-40 focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400/40 focus-visible:ring-offset-2 focus-visible:ring-offset-[#0b0c0d]";

const AuditPagination = ({ page, setPage, limit, total }) => (
  <motion.div
    initial={{ opacity: 0, y: 10 }}
    animate={{ opacity: 1, y: 0 }}
    transition={{ duration: 0.3 }}
    className="flex items-center justify-between border-t border-gray-800/80 bg-[#0b0c0d]/40 px-6 py-4"
  >
    <p className="font-mono text-[10px] uppercase tracking-eyebrow text-gray-500">
      Showing {(page - 1) * limit + 1} to {Math.min(page * limit, total)} of {total} logs
    </p>
    <div className="flex gap-2">
      <button onClick={() => setPage(page - 1)} disabled={page === 1} className={pageButton}>
        Previous
      </button>
      <button
        onClick={() => setPage(page + 1)}
        disabled={page * limit >= total}
        className={pageButton}
      >
        Next
      </button>
    </div>
  </motion.div>
);

export default AuditPagination;
