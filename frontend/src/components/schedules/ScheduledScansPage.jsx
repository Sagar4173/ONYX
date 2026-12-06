import { useState, useEffect, useCallback } from "react";
import { motion } from "framer-motion";
import { PlusIcon, FunnelIcon, ClockIcon } from "@heroicons/react/24/outline";
import { PageContainer, PageHeader } from "../../layouts";
import { schedulesAPI, getApiErrorMessage } from "../../services/api";
import ScheduleCard from "./ScheduleCard";
import ScheduleForm from "./ScheduleForm";
import toast from "react-hot-toast";

const ScheduledScansPage = () => {
  const [schedules, setSchedules] = useState([]);
  const [loading, setLoading] = useState(true);
  const [showForm, setShowForm] = useState(false);
  const [editingSchedule, setEditingSchedule] = useState(null);
  const [filterProject, setFilterProject] = useState("");

  const loadSchedules = useCallback(async () => {
    try {
      const params = {};
      if (filterProject) params.project_id = filterProject;
      const data = await schedulesAPI.listSchedules(params);
      setSchedules(data.schedules || []);
    } catch (err) {
      if (err.response?.status !== 401) {
        toast.error("Failed to load schedules");
      }
    } finally {
      setLoading(false);
    }
  }, [filterProject]);

  useEffect(() => {
    loadSchedules();
  }, [loadSchedules]);

  const handleCreate = async (data) => {
    try {
      await schedulesAPI.createSchedule(data);
      toast.success("Schedule created");
      setShowForm(false);
      loadSchedules();
    } catch (err) {
      toast.error(getApiErrorMessage(err, "Failed to create schedule"));
    }
  };

  const handleUpdate = async (data) => {
    if (!editingSchedule) return;
    try {
      await schedulesAPI.updateSchedule(editingSchedule.id, data);
      toast.success("Schedule updated");
      setEditingSchedule(null);
      loadSchedules();
    } catch (err) {
      toast.error(getApiErrorMessage(err, "Failed to update schedule"));
    }
  };

  const handleDelete = () => {
    loadSchedules();
  };

  const activeSchedules = schedules.filter((s) => s.enabled);
  const pausedSchedules = schedules.filter((s) => !s.enabled);

  if (loading) {
    return (
      <PageContainer>
        <PageHeader title="Scheduled Scans" description="Automated security scanning" />
        <div className="space-y-4">
          {[1, 2, 3].map((i) => (
            <div
              key={i}
              className="h-32 animate-pulse rounded-panel border border-gray-800/70 bg-gray-800/30"
            />
          ))}
        </div>
      </PageContainer>
    );
  }

  return (
    <PageContainer>
      <PageHeader
        title="Scheduled Scans"
        description="Cron-based automatic security scanning"
        actions={
          <button
            onClick={() => setShowForm(true)}
            className="inline-flex items-center gap-2 rounded-onyx bg-brass-400 px-4 py-2 text-sm font-semibold text-gray-950 transition-colors hover:bg-brass-300 focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400/40 focus-visible:ring-offset-2 focus-visible:ring-offset-[#0b0c0d]"
          >
            <PlusIcon className="h-4 w-4" />
            New Schedule
          </button>
        }
      />

      <div className="mb-6 flex items-center gap-3">
        <div className="relative max-w-xs flex-1">
          <FunnelIcon className="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-gray-600" />
          <input
            type="text"
            value={filterProject}
            onChange={(e) => setFilterProject(e.target.value)}
            placeholder="Filter by project ID..."
            className="w-full rounded-onyx border border-gray-800 bg-[#0b0c0d] py-2 pl-9 pr-3 text-sm text-white placeholder-gray-600 transition-colors focus:border-brass-400/50 focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400/30"
          />
        </div>
        <span className="font-mono text-[10px] uppercase tracking-eyebrow text-gray-600">
          {schedules.length} schedule{schedules.length !== 1 ? "s" : ""}
        </span>
      </div>

      {schedules.length === 0 ? (
        <motion.div
          initial={{ opacity: 0, y: 20 }}
          animate={{ opacity: 1, y: 0 }}
          className="py-20 text-center"
        >
          <div className="mx-auto mb-4 flex h-14 w-14 items-center justify-center rounded-panel border border-gray-800/80 bg-[#0e1011]">
            <ClockIcon className="h-7 w-7 text-gray-600" />
          </div>
          <h3 className="mb-2 font-display text-xl text-gray-200">No schedules yet</h3>
          <p className="mx-auto mb-6 max-w-md text-sm leading-relaxed text-gray-500">
            Create automated scan schedules to run security scans on your projects at regular
            intervals.
          </p>
          <button
            onClick={() => setShowForm(true)}
            className="inline-flex items-center gap-2 rounded-onyx bg-brass-400 px-5 py-2.5 text-sm font-semibold text-gray-950 transition-colors hover:bg-brass-300 focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400/40 focus-visible:ring-offset-2 focus-visible:ring-offset-[#0b0c0d]"
          >
            <PlusIcon className="h-4 w-4" />
            Create Your First Schedule
          </button>
        </motion.div>
      ) : (
        <div className="space-y-8">
          {activeSchedules.length > 0 && (
            <div>
              <h3 className="mb-3 font-mono text-[10px] uppercase tracking-eyebrow text-gray-600">
                Active ({activeSchedules.length})
              </h3>
              <div className="grid gap-4">
                {activeSchedules.map((schedule) => (
                  <ScheduleCard
                    key={schedule.id}
                    schedule={schedule}
                    onUpdate={loadSchedules}
                    onDelete={handleDelete}
                  />
                ))}
              </div>
            </div>
          )}
          {pausedSchedules.length > 0 && (
            <div>
              <h3 className="mb-3 font-mono text-[10px] uppercase tracking-eyebrow text-gray-600">
                Paused ({pausedSchedules.length})
              </h3>
              <div className="grid gap-4">
                {pausedSchedules.map((schedule) => (
                  <ScheduleCard
                    key={schedule.id}
                    schedule={schedule}
                    onUpdate={loadSchedules}
                    onDelete={handleDelete}
                  />
                ))}
              </div>
            </div>
          )}
        </div>
      )}

      {showForm && <ScheduleForm onSubmit={handleCreate} onCancel={() => setShowForm(false)} />}

      {editingSchedule && (
        <ScheduleForm
          initial={editingSchedule}
          onSubmit={handleUpdate}
          onCancel={() => setEditingSchedule(null)}
        />
      )}
    </PageContainer>
  );
};

export default ScheduledScansPage;
