import { motion } from "framer-motion";
import {
  CheckCircleIcon,
  XCircleIcon,
  ArrowPathIcon,
  ExclamationTriangleIcon,
} from "@heroicons/react/24/solid";

const EVENT_ICONS = {
  scan_started: ArrowPathIcon,
  scan_completed: CheckCircleIcon,
  scan_partial: ExclamationTriangleIcon,
  scan_failed: XCircleIcon,
  finding_detected: ExclamationTriangleIcon,
};

const EVENT_COLORS = {
  scan_started: "text-brass-300",
  scan_completed: "text-green-400",
  scan_partial: "text-amber-300",
  scan_failed: "text-red-300",
  finding_detected: "text-amber-300",
};

const ActivityTimeline = ({ events = [], isScanActive = false }) => {
  if (events.length === 0) {
    return (
      <div className="rounded-panel border border-gray-800/80 bg-[#0e1011] p-5">
        <p className="eyebrow">Activity</p>
        <h3 className="mt-1 font-display text-xl text-white">Recent events</h3>
        <div className="mt-6 flex items-center justify-center rounded-onyx border border-gray-800/60 bg-[#0b0c0d] py-8">
          <div className="text-center">
            {isScanActive ? (
              <span className="mb-2 inline-flex items-center gap-2 font-mono text-[10px] uppercase tracking-eyebrow text-brass-300">
                <span className="h-1.5 w-1.5 rounded-full bg-brass-400" />
                Scan in progress
              </span>
            ) : (
              <p className="font-mono text-[10px] uppercase tracking-eyebrow text-gray-600">
                No recent activity
              </p>
            )}
          </div>
        </div>
      </div>
    );
  }

  return (
    <div className="rounded-panel border border-gray-800/80 bg-[#0e1011] p-5">
      <p className="eyebrow">Activity</p>
      <h3 className="mt-1 font-display text-xl text-white">Recent events</h3>
      <div className="relative mt-5">
        <div className="absolute bottom-2 left-[13px] top-2 w-px bg-gray-800" />
        <div className="space-y-4">
          {events.map((event, i) => {
            const Icon = EVENT_ICONS[event.type] || ArrowPathIcon;
            const color = EVENT_COLORS[event.type] || "text-gray-500";
            return (
              <motion.div
                key={event.id || i}
                className="flex items-start gap-3"
                initial={{ opacity: 0, x: -6 }}
                animate={{ opacity: 1, x: 0 }}
                transition={{ delay: i * 0.04, duration: 0.2 }}
              >
                <div
                  className={`relative z-10 flex h-7 w-7 flex-shrink-0 items-center justify-center rounded-full border border-gray-800 bg-[#0b0c0d] ${color}`}
                >
                  <Icon className="h-3.5 w-3.5" />
                </div>
                <div className="min-w-0 flex-1 pt-0.5">
                  <p className="text-sm text-gray-300">{event.description}</p>
                  <p className="mt-1 font-mono text-[10px] text-gray-600">{event.timestamp}</p>
                </div>
              </motion.div>
            );
          })}
        </div>
      </div>
    </div>
  );
};

export default ActivityTimeline;
