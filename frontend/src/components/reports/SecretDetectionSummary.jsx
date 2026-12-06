import { motion } from "framer-motion";
import { ShieldCheckIcon, InformationCircleIcon } from "@heroicons/react/24/outline";

const SecretDetectionSummary = ({ filteredFindings }) => {
  const secretFindings = filteredFindings.filter(
    (f) =>
      f.scanner?.toLowerCase() === "gitleaks" ||
      f.title?.toLowerCase().includes("secret") ||
      f.title?.toLowerCase().includes("credential")
  );
  const placeholderCount = secretFindings.filter((f) => f.metadata?.is_placeholder).length;
  const exampleFileCount = secretFindings.filter(
    (f) => f.metadata?.is_example_file && !f.metadata?.is_placeholder
  ).length;
  const realSecretCount = secretFindings.filter((f) => f.metadata?.is_likely_real !== false).length;

  if (secretFindings.length === 0) return null;

  return (
    <motion.div
      initial={{ opacity: 0, y: 10 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.25 }}
      className="rounded-panel border border-gray-800/80 bg-[#0e1011] p-4"
    >
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <h4 className="flex items-center font-display text-lg text-white">
          <ShieldCheckIcon className="mr-2 h-4 w-4 text-brass-300" />
          Secret Detection Summary
        </h4>
        <span className="font-mono text-[10px] uppercase tracking-wider text-gray-500">
          {secretFindings.length} secret-related finding
          {secretFindings.length !== 1 ? "s" : ""}
        </span>
      </div>
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-3 sm:gap-4">
        {realSecretCount > 0 && (
          <div className="rounded-onyx border border-red-500/25 bg-red-500/[0.05] p-3 text-center">
            <div className="font-display text-2xl leading-none text-red-300">{realSecretCount}</div>
            <div className="mt-1 font-mono text-[9px] uppercase tracking-wider text-red-300">
              Likely Real
            </div>
            <div className="mt-1 text-[10px] text-gray-500">Requires Action</div>
          </div>
        )}
        {placeholderCount > 0 && (
          <div className="rounded-onyx border border-blue-500/25 bg-blue-500/[0.05] p-3 text-center">
            <div className="font-display text-2xl leading-none text-blue-300">
              {placeholderCount}
            </div>
            <div className="mt-1 font-mono text-[9px] uppercase tracking-wider text-blue-300">
              Placeholders
            </div>
            <div className="mt-1 text-[10px] text-gray-500">Example Values</div>
          </div>
        )}
        {exampleFileCount > 0 && (
          <div className="rounded-onyx border border-orange-500/25 bg-orange-500/[0.05] p-3 text-center">
            <div className="font-display text-2xl leading-none text-orange-300">
              {exampleFileCount}
            </div>
            <div className="mt-1 font-mono text-[9px] uppercase tracking-wider text-orange-300">
              In Example Files
            </div>
            <div className="mt-1 text-[10px] text-gray-500">Verify If Real</div>
          </div>
        )}
      </div>
      {placeholderCount > 0 || exampleFileCount > 0 ? (
        <p className="mt-3 flex items-start text-xs leading-relaxed text-gray-500">
          <InformationCircleIcon className="mr-1.5 mt-0.5 h-4 w-4 shrink-0" />
          <span>
            Placeholder credentials in .env.example, README.md, or documentation files are flagged
            for awareness but typically don't require immediate action. Always verify secrets in
            example files aren't accidentally real.
          </span>
        </p>
      ) : null}
    </motion.div>
  );
};

export default SecretDetectionSummary;
