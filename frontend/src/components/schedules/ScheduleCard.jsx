import { useState } from "react";
import { motion } from "framer-motion";
import {
  PlayIcon,
  PauseIcon,
  TrashIcon,
  ClockIcon,
  ArrowPathIcon,
  ChevronDownIcon,
} from "@heroicons/react/24/outline";
import { schedulesAPI } from "../../services/api";
import { normalizeScheduleScanTypes } from "../../utils/scanTypes";
import toast from "react-hot-toast";

const CRON_PRESETS = [
  { label: "Every hour", value: "0 * * * *" },
  { label: "Daily at midnight", value: "0 0 * * *" },
  { label: "Daily at 2 AM", value: "0 2 * * *" },
  { label: "Weekly on Sunday", value: "0 0 * * 0" },
  { label: "Every 6 hours", value: "0 */6 * * *" },
  { label: "Every 12 hours", value: "0 */12 * * *" },
  { label: "Custom", value: "custom" },
];

const getCronDescription = (cron) => {
  const preset = CRON_PRESETS.find((p) => p.value === cron);
  if (preset && preset.label !== "Custom") return preset.label;
  const parts = cron.split(" ");
  if (parts.length !== 5) return cron;
  const [min, hour, dom, mon, dow] = parts;
  if (min === "0" && hour === "2" && dom === "*" && mon === "*" && dow === "*")
    return "Daily at 2 AM";
  if (min === "0" && hour === "0" && dom === "*" && mon === "*" && dow === "*")
    return "Daily at midnight";
  if (min === "0" && hour === "*" && dom === "*" && mon === "*" && dow === "*") return "Every hour";
  return cron;
};

const STATUS_TONES = {
  success: "border-green-500/25 bg-green-500/[0.07] text-green-300",
  completed: "border-green-500/25 bg-green-500/[0.07] text-green-300",
  failed: "border-red-500/25 bg-red-500/[0.07] text-red-300",
  running: "border-brass-500/25 bg-brass-500/[0.07] text-brass-200",
};

const getStatusBadge = (status) => {
  const cls = STATUS_TONES[status] || "border-gray-800 bg-gray-800/40 text-gray-400";
  return (
    <span
      className={`rounded-full border px-2 py-0.5 font-mono text-[10px] uppercase tracking-wider ${cls}`}
    >
      {status || "pending"}
    </span>
  );
};

const ScheduleCard = ({ schedule, onUpdate, onDelete }) => {
  const [toggling, setToggling] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [triggering, setTriggering] = useState(false);
  const [expanded, setExpanded] = useState(false);

  const handleToggle = async () => {
    setToggling(true);
    try {
      await schedulesAPI.toggleSchedule(schedule.id);
      toast.success(schedule.enabled ? "Schedule paused" : "Schedule resumed");
      if (onUpdate) onUpdate();
    } catch (err) {
      toast.error("Failed to toggle schedule");
    } finally {
      setToggling(false);
    }
  };

  const handleDelete = async () => {
    setDeleting(true);
    try {
      await schedulesAPI.deleteSchedule(schedule.id);
      toast.success("Schedule deleted");
      if (onDelete) onDelete();
    } catch (err) {
      toast.error("Failed to delete schedule");
    } finally {
      setDeleting(false);
    }
  };

  const handleTrigger = async () => {
    setTriggering(true);
    try {
      await schedulesAPI.triggerRun(schedule.id);
      toast.success("Scan triggered");
      if (onUpdate) onUpdate();
    } catch (err) {
      toast.error("Failed to trigger scan");
    } finally {
      setTriggering(false);
    }
  };

  const formatDate = (dateStr) => {
    if (!dateStr) return "Never";
    const d = new Date(dateStr);
    return d.toLocaleDateString() + " " + d.toLocaleTimeString();
  };

  return (
    <motion.div
      layout
      initial={{ opacity: 0, y: 20 }}
      animate={{ opacity: 1, y: 0 }}
      className="rounded-panel border border-gray-800/80 bg-[#0e1011] p-5 transition-colors hover:border-brass-500/30"
    >
      <div className="mb-4 flex items-start justify-between gap-4">
        <div className="flex min-w-0 items-center gap-3">
          <div className="rounded-onyx border border-brass-500/20 bg-brass-500/[0.06] p-2">
            <ClockIcon className="h-4 w-4 text-brass-300" />
          </div>
          <div className="min-w-0">
            <h3 className="truncate text-sm font-semibold text-white">{schedule.name}</h3>
            {schedule.description && (
              <p className="mt-0.5 truncate text-xs text-gray-500">{schedule.description}</p>
            )}
          </div>
        </div>
        <div className="flex flex-shrink-0 items-center gap-2">
          {getStatusBadge(schedule.last_status)}
          <span
            className={`h-1.5 w-1.5 rounded-full ${schedule.enabled ? "bg-green-400" : "bg-gray-600"}`}
          />
        </div>
      </div>

      <div className="mb-4 grid grid-cols-2 gap-x-4 gap-y-3">
        <div>
          <span className="font-mono text-[10px] uppercase tracking-eyebrow text-gray-600">
            Target
          </span>
          <p className="mt-0.5 truncate font-mono text-[11px] text-gray-300">{schedule.target}</p>
        </div>
        <div>
          <span className="font-mono text-[10px] uppercase tracking-eyebrow text-gray-600">
            Schedule
          </span>
          <p className="mt-0.5 text-xs text-gray-300">
            {getCronDescription(schedule.cron_expression)}
          </p>
        </div>
        <div>
          <span className="font-mono text-[10px] uppercase tracking-eyebrow text-gray-600">
            Scan Types
          </span>
          <div className="mt-1 flex flex-wrap gap-1">
            {normalizeScheduleScanTypes(schedule.scan_types).map((st) => (
              <span
                key={st}
                className="rounded border border-gray-800 bg-gray-800/40 px-1.5 py-0.5 font-mono text-[10px] uppercase tracking-wider text-gray-400"
              >
                {st}
              </span>
            ))}
          </div>
        </div>
        <div>
          <span className="font-mono text-[10px] uppercase tracking-eyebrow text-gray-600">
            Next Run
          </span>
          <p className="mt-0.5 text-xs text-gray-300">{formatDate(schedule.next_run)}</p>
        </div>
      </div>

      <div className="flex flex-wrap items-center gap-2 border-t border-gray-800/70 pt-3">
        <button
          onClick={handleTrigger}
          disabled={triggering}
          className="inline-flex items-center gap-1.5 rounded-onyx border border-brass-500/25 bg-brass-500/[0.07] px-3 py-1.5 text-xs font-medium text-brass-200 transition-colors hover:bg-brass-500/[0.12] disabled:cursor-not-allowed disabled:opacity-50 focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400/40"
        >
          <PlayIcon className="h-3.5 w-3.5" />
          Run Now
        </button>
        <button
          onClick={handleToggle}
          disabled={toggling}
          className="inline-flex items-center gap-1.5 rounded-onyx border border-gray-800 bg-[#0b0c0d] px-3 py-1.5 text-xs font-medium text-gray-300 transition-colors hover:border-gray-700 hover:text-white disabled:cursor-not-allowed disabled:opacity-50 focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400/40"
        >
          {schedule.enabled ? (
            <PauseIcon className="h-3.5 w-3.5" />
          ) : (
            <ArrowPathIcon className="h-3.5 w-3.5" />
          )}
          {schedule.enabled ? "Pause" : "Resume"}
        </button>
        <button
          onClick={() => setExpanded(!expanded)}
          className="inline-flex items-center gap-1.5 rounded-onyx border border-gray-800 bg-[#0b0c0d] px-3 py-1.5 text-xs font-medium text-gray-400 transition-colors hover:border-gray-700 hover:text-gray-200 focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400/40"
        >
          <ChevronDownIcon
            className={`h-3.5 w-3.5 transition-transform ${expanded ? "rotate-180" : ""}`}
          />
          History
        </button>
        <button
          onClick={handleDelete}
          disabled={deleting}
          className="ml-auto inline-flex items-center gap-1.5 rounded-onyx border border-red-500/20 bg-red-500/[0.07] px-3 py-1.5 text-xs font-medium text-red-300 transition-colors hover:bg-red-500/[0.12] disabled:cursor-not-allowed disabled:opacity-50 focus:outline-none focus-visible:ring-2 focus-visible:ring-red-500/40"
        >
          <TrashIcon className="h-3.5 w-3.5" />
          Delete
        </button>
      </div>

      {expanded && (
        <motion.div
          initial={{ height: 0, opacity: 0 }}
          animate={{ height: "auto", opacity: 1 }}
          className="mt-3 border-t border-gray-800/70 pt-3"
        >
          <ScheduleHistory scheduleId={schedule.id} />
        </motion.div>
      )}
    </motion.div>
  );
};

const ScheduleHistory = ({ scheduleId }) => {
  const [history, setHistory] = useState([]);
  const [loading, setLoading] = useState(true);

  useState(() => {
    const load = async () => {
      try {
        const data = await schedulesAPI.getScheduleHistory(scheduleId);
        setHistory(data.history || []);
      } catch {
        // ignore
      } finally {
        setLoading(false);
      }
    };
    load();
  }, [scheduleId]);

  if (loading) {
    return <div className="py-2 text-center text-xs text-gray-500">Loading history...</div>;
  }

  if (history.length === 0) {
    return <div className="py-2 text-center text-xs text-gray-500">No runs yet</div>;
  }

  return (
    <div className="space-y-1.5">
      {history.map((run, i) => (
        <div
          key={run.scan_id || i}
          className="flex items-center justify-between rounded-onyx border border-gray-800/70 bg-[#0b0c0d] px-2 py-1.5 text-xs"
        >
          <div className="flex items-center gap-2">
            <span className="font-mono text-gray-400">{run.scan_id?.slice(0, 8)}...</span>
            {getStatusBadge(run.status)}
          </div>
          <div className="flex items-center gap-3 text-gray-500">
            <span>{run.total_findings || 0} findings</span>
            <span>{run.created_at ? new Date(run.created_at).toLocaleTimeString() : ""}</span>
          </div>
        </div>
      ))}
    </div>
  );
};

export default ScheduleCard;
