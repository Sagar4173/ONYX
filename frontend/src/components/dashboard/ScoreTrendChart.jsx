import { useRef, useEffect } from "react";
import { motion } from "framer-motion";
import { ChartBarIcon } from "@heroicons/react/24/outline";
import { EmptyState } from "../../layouts";

const BRASS = "#d3a747";
const CRIMSON = "#d06f66";

const ScoreTrendChart = ({ reports = [] }) => {
  const canvasRef = useRef(null);

  const dataPoints = reports
    .filter((r) => r.security_score != null)
    .map((r) => ({ score: r.security_score, date: new Date(r.created_at) }))
    .sort((a, b) => a.date - b.date);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas || dataPoints.length < 2) return;
    const ctx = canvas.getContext("2d");
    const dpr = window.devicePixelRatio || 1;
    const rect = canvas.getBoundingClientRect();
    canvas.width = rect.width * dpr;
    canvas.height = rect.height * dpr;
    ctx.scale(dpr, dpr);
    const w = rect.width;
    const h = rect.height;
    const pad = { top: 20, right: 16, bottom: 28, left: 36 };
    const plotW = w - pad.left - pad.right;
    const plotH = h - pad.top - pad.bottom;

    const xMin = dataPoints[0].date.getTime();
    const xMax = dataPoints[dataPoints.length - 1].date.getTime();

    const x = (d) => pad.left + ((d.getTime() - xMin) / Math.max(xMax - xMin, 1)) * plotW;
    const y = (s) => pad.top + plotH - (s / 100) * plotH;

    ctx.clearRect(0, 0, w, h);

    // Hairline grid and mono axis labels.
    ctx.lineWidth = 1;
    ctx.font = "9px 'JetBrains Mono Variable', ui-monospace, monospace";
    for (let i = 0; i <= 4; i++) {
      const gy = pad.top + (plotH / 4) * i;
      ctx.strokeStyle = "rgba(244, 241, 234, 0.06)";
      ctx.beginPath();
      ctx.moveTo(pad.left, gy);
      ctx.lineTo(w - pad.right, gy);
      ctx.stroke();
      ctx.fillStyle = "#74716a";
      ctx.textAlign = "right";
      ctx.fillText(Math.round(100 - 25 * i).toString(), pad.left - 8, gy + 3);
    }

    const lastScore = dataPoints[dataPoints.length - 1].score;
    const lineColor = lastScore >= 60 ? BRASS : CRIMSON;

    const gradient = ctx.createLinearGradient(0, pad.top, 0, h - pad.bottom);
    gradient.addColorStop(0, lastScore >= 60 ? "rgba(211,167,71,0.16)" : "rgba(208,111,102,0.16)");
    gradient.addColorStop(1, "rgba(0,0,0,0)");

    ctx.beginPath();
    ctx.moveTo(x(dataPoints[0].date), pad.top + plotH);
    dataPoints.forEach((p) => ctx.lineTo(x(p.date), y(p.score)));
    ctx.lineTo(x(dataPoints[dataPoints.length - 1].date), pad.top + plotH);
    ctx.closePath();
    ctx.fillStyle = gradient;
    ctx.fill();

    ctx.beginPath();
    dataPoints.forEach((p, i) => {
      const px = x(p.date);
      const py = y(p.score);
      if (i === 0) ctx.moveTo(px, py);
      else {
        const prevX = x(dataPoints[i - 1].date);
        const cp1x = prevX + (px - prevX) / 2;
        ctx.bezierCurveTo(cp1x, y(dataPoints[i - 1].score), cp1x, py, px, py);
      }
    });
    ctx.strokeStyle = lineColor;
    ctx.lineWidth = 1.75;
    ctx.stroke();

    dataPoints.forEach((p) => {
      ctx.beginPath();
      ctx.arc(x(p.date), y(p.score), 2.25, 0, Math.PI * 2);
      ctx.fillStyle = lineColor;
      ctx.fill();
    });
  }, [dataPoints]);

  if (dataPoints.length < 2) {
    return (
      <motion.div
        initial={{ opacity: 0 }}
        animate={{ opacity: 1 }}
        transition={{ duration: 0.25 }}
        className="flex h-[220px] items-center justify-center"
      >
        <EmptyState
          icon={ChartBarIcon}
          title="No trend data"
          description="Run scans to see your security score trend over time"
        />
      </motion.div>
    );
  }

  return (
    <motion.div
      initial={{ opacity: 0, y: 6 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.3 }}
    >
      <canvas ref={canvasRef} className="h-[220px] w-full" />
    </motion.div>
  );
};

export default ScoreTrendChart;
