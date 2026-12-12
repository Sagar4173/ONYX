import { useEffect, useRef } from "react";
import { motion } from "framer-motion";
import { CodeBracketIcon, EyeIcon, CubeIcon, ServerIcon } from "@heroicons/react/24/outline";

const scanTypes = [
  {
    key: "sast",
    label: "Static Analysis",
    icon: CodeBracketIcon,
    color: "#d3a747",
  },
  {
    key: "secrets",
    label: "Secret Detection",
    icon: EyeIcon,
    color: "#ac8562",
  },
  {
    key: "container",
    label: "Container Scan",
    icon: CubeIcon,
    color: "#5daf78",
  },
  {
    key: "infrastructure",
    label: "Infrastructure",
    icon: ServerIcon,
    color: "#d78a4e",
  },
];

const getCount = (data, key) => {
  if (!data) return 0;
  if (typeof data[key] === "number") return data[key];
  if (data[key]?.total_runs) return data[key].total_runs;
  const map = {
    sast: ["semgrep", "bandit", "eslint", "ai-app"],
    secrets: ["gitleaks", "trufflehog"],
    container: ["trivy", "grype"],
    infrastructure: ["checkov", "tfsec"],
  };
  return (map[key] || []).reduce((a, s) => a + (data[s]?.total_runs || 0), 0);
};

const getTotal = (data) => {
  if (!data) return 0;
  return scanTypes.reduce((a, t) => a + getCount(data, t.key), 0);
};

const Donut = ({ value, total, color }) => {
  const ref = useRef();
  useEffect(() => {
    const cvs = ref.current;
    if (!cvs) return;
    const ctx = cvs.getContext("2d");
    const dpr = window.devicePixelRatio || 1;
    const s = 75;
    cvs.width = s * dpr;
    cvs.height = s * dpr;
    cvs.style.width = `${s}px`;
    cvs.style.height = `${s}px`;
    ctx.scale(dpr, dpr);
    ctx.clearRect(0, 0, s, s);
    const cx = s / 2;
    const cy = s / 2;
    const r = 28;
    const lw = 5;
    ctx.beginPath();
    ctx.arc(cx, cy, r, 0, Math.PI * 2);
    ctx.strokeStyle = "rgba(244,241,234,0.07)";
    ctx.lineWidth = lw;
    ctx.stroke();
    if (total > 0 && value > 0) {
      const pct = value / total;
      ctx.beginPath();
      ctx.arc(cx, cy, r, -Math.PI / 2, -Math.PI / 2 + Math.PI * 2 * pct);
      ctx.strokeStyle = color;
      ctx.lineWidth = lw;
      ctx.lineCap = "round";
      ctx.stroke();
      ctx.fillStyle = color;
      ctx.font = `600 ${Math.round(12 * dpr)}px "Instrument Sans", sans-serif`;
      ctx.textAlign = "center";
      ctx.textBaseline = "middle";
      ctx.fillText(`${Math.round(pct * 100)}%`, cx, cy);
    }
  }, [value, total, color]);
  return <canvas ref={ref} className="flex-shrink-0" />;
};

const ScanTypeDistribution = ({ data }) => {
  const total = getTotal(data);
  return (
    <motion.div
      className="grid grid-cols-2 gap-4"
      initial="hidden"
      animate="show"
      variants={{ hidden: {}, show: { transition: { staggerChildren: 0.08 } } }}
    >
      {scanTypes.map((type) => {
        const count = getCount(data, type.key);
        return (
          <motion.div
            key={type.key}
            variants={{
              hidden: { opacity: 0, y: 15 },
              show: { opacity: 1, y: 0 },
            }}
            className="rounded-panel border border-gray-800/80 bg-[#0b0c0d] p-4 transition-colors hover:border-gray-700"
          >
            <div className="mb-3 flex items-center justify-between gap-2">
              <div
                className="inline-flex rounded-onyx border p-2.5"
                style={{ borderColor: `${type.color}33`, backgroundColor: `${type.color}14` }}
              >
                <type.icon className="h-4 w-4" style={{ color: type.color }} />
              </div>
              {total > 0 && <Donut value={count} total={total} color={type.color} />}
            </div>
            <p className="font-display text-2xl leading-none text-white">{count}</p>
            <p className="mt-1.5 font-mono text-[9px] uppercase tracking-eyebrow text-gray-500">
              {type.label}
            </p>
          </motion.div>
        );
      })}
    </motion.div>
  );
};

export default ScanTypeDistribution;
