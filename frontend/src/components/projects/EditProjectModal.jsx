import { motion, AnimatePresence } from "framer-motion";
import { useState } from "react";
import {
  XMarkIcon,
  PencilIcon,
  InformationCircleIcon,
  CodeBracketIcon,
  ShieldCheckIcon,
  CheckCircleIcon,
  TagIcon,
  EyeIcon,
} from "@heroicons/react/24/outline";
import { Button, Modal } from "../ui/StyleComponents";

const SCANNER_OPTIONS = [
  { value: "sast", label: "SAST", description: "Static Application Security Testing" },
  { value: "secrets", label: "Secrets", description: "Secret & credential detection" },
  { value: "dependency", label: "Dependencies", description: "Dependency vulnerability scanning" },
  { value: "container", label: "Container", description: "Container image security scanning" },
  { value: "iac", label: "IaC", description: "Infrastructure as Code scanning" },
  { value: "dast", label: "DAST", description: "Dynamic Application Security Testing" },
];

const TABS = [
  { id: "basic", label: "Basic Info", icon: InformationCircleIcon },
  { id: "repository", label: "Repository", icon: CodeBracketIcon },
  { id: "scanners", label: "Scanners", icon: ShieldCheckIcon },
  { id: "tags", label: "Tags", icon: TagIcon },
];

const inputClasses =
  "w-full rounded-onyx border border-gray-800 bg-[#0b0c0d] px-3.5 py-2.5 text-sm text-white placeholder:text-gray-600 focus:border-brass-400/50 focus:outline-none focus:ring-1 focus:ring-brass-400/30 transition-colors";

const labelClasses = "mb-2 block font-mono text-[10px] uppercase tracking-eyebrow text-gray-500";

const LivePreviewCard = ({ editForm }) => (
  <div className="rounded-panel border border-gray-800/80 bg-[#0b0c0d] p-4">
    <div className="mb-3 flex items-center gap-2">
      <EyeIcon className="h-4 w-4 text-brass-400" />
      <span className="font-mono text-[10px] uppercase tracking-eyebrow text-gray-500">
        Live preview
      </span>
    </div>
    <div className="flex items-center gap-2">
      <span className="h-1.5 w-1.5 rounded-full bg-brass-400" />
      <span className="truncate text-sm font-medium text-white">
        {editForm.name || "Untitled Project"}
      </span>
      <span className="rounded-full border border-gray-800 px-1.5 py-0.5 font-mono text-[9px] uppercase tracking-wider text-gray-500">
        {editForm.priority}
      </span>
    </div>
    <p className="mt-1.5 line-clamp-2 text-xs text-gray-500">
      {editForm.description || "No description"}
    </p>
    {editForm.tags?.length > 0 && (
      <div className="mt-3 flex flex-wrap gap-1">
        {editForm.tags.slice(0, 4).map((tag) => (
          <span
            key={tag}
            className="rounded border border-gray-800 px-1.5 py-0.5 font-mono text-[9px] text-gray-500"
          >
            {tag}
          </span>
        ))}
        {editForm.tags.length > 4 && (
          <span className="font-mono text-[9px] text-gray-600">+{editForm.tags.length - 4}</span>
        )}
      </div>
    )}
    <div className="mt-3 flex flex-wrap gap-1">
      {editForm.scan_config?.enabled_scanners?.slice(0, 4).map((scanner) => (
        <span
          key={scanner}
          className="rounded border border-brass-500/20 bg-brass-500/[0.06] px-1.5 py-0.5 font-mono text-[9px] uppercase tracking-wider text-brass-300"
        >
          {scanner}
        </span>
      ))}
    </div>
    <p className="mt-3 border-t border-gray-800/70 pt-2.5 font-mono text-[9px] uppercase tracking-wider text-gray-600">
      {(editForm.category || "other").replace(/_/g, " ")} · {editForm.status || "active"}
    </p>
  </div>
);

const EditProjectModal = ({
  isOpen,
  onClose,
  editForm,
  setEditForm,
  tagInput,
  setTagInput,
  onAddTag,
  onRemoveTag,
  onToggleScanner,
  onSubmit,
  isPending,
}) => {
  const [activeTab, setActiveTab] = useState("basic");

  const renderTab = () => {
    switch (activeTab) {
      case "basic":
        return (
          <div className="space-y-5">
            <div className="grid grid-cols-1 gap-5 md:grid-cols-2">
              <div>
                <label className={labelClasses}>
                  Project name <span className="text-red-400">*</span>
                </label>
                <input
                  type="text"
                  value={editForm.name}
                  onChange={(e) => setEditForm((prev) => ({ ...prev, name: e.target.value }))}
                  placeholder="My Awesome Project"
                  className={inputClasses}
                  required
                />
              </div>
              <div>
                <label className={labelClasses}>Category</label>
                <select
                  value={editForm.category}
                  onChange={(e) => setEditForm((prev) => ({ ...prev, category: e.target.value }))}
                  className={`${inputClasses} cursor-pointer [&>option]:bg-[#0e1011]`}
                >
                  <option value="web_application">Web Application</option>
                  <option value="api_service">API Service</option>
                  <option value="mobile_app">Mobile App</option>
                  <option value="microservice">Microservice</option>
                  <option value="library">Library</option>
                  <option value="infrastructure">Infrastructure</option>
                  <option value="other">Other</option>
                </select>
              </div>
            </div>
            <div>
              <label className={labelClasses}>Description</label>
              <textarea
                value={editForm.description}
                onChange={(e) => setEditForm((prev) => ({ ...prev, description: e.target.value }))}
                placeholder="Describe your project..."
                rows={3}
                className={`${inputClasses} resize-none`}
              />
            </div>
            <div className="grid grid-cols-1 gap-5 md:grid-cols-2">
              <div>
                <label className={labelClasses}>Priority</label>
                <select
                  value={editForm.priority}
                  onChange={(e) => setEditForm((prev) => ({ ...prev, priority: e.target.value }))}
                  className={`${inputClasses} cursor-pointer [&>option]:bg-[#0e1011]`}
                >
                  <option value="low">Low</option>
                  <option value="medium">Medium</option>
                  <option value="high">High</option>
                  <option value="critical">Critical</option>
                </select>
              </div>
              <div>
                <label className={labelClasses}>Status</label>
                <select
                  value={editForm.status}
                  onChange={(e) => setEditForm((prev) => ({ ...prev, status: e.target.value }))}
                  className={`${inputClasses} cursor-pointer [&>option]:bg-[#0e1011]`}
                >
                  <option value="active">Active</option>
                  <option value="inactive">Inactive</option>
                  <option value="archived">Archived</option>
                </select>
              </div>
            </div>
          </div>
        );
      case "repository":
        return (
          <div className="space-y-5">
            <div className="grid grid-cols-1 gap-5 md:grid-cols-2">
              <div>
                <label className={labelClasses}>Repository URL</label>
                <input
                  type="url"
                  value={editForm.repository.url}
                  onChange={(e) =>
                    setEditForm((prev) => ({
                      ...prev,
                      repository: { ...prev.repository, url: e.target.value },
                    }))
                  }
                  placeholder="https://github.com/user/repo"
                  className={inputClasses}
                />
              </div>
              <div>
                <label className={labelClasses}>Default branch</label>
                <input
                  type="text"
                  value={editForm.repository.branch}
                  onChange={(e) =>
                    setEditForm((prev) => ({
                      ...prev,
                      repository: { ...prev.repository, branch: e.target.value },
                    }))
                  }
                  placeholder="main"
                  className={inputClasses}
                />
              </div>
            </div>
            <div>
              <label className={labelClasses}>Access token (private repositories)</label>
              <input
                type="password"
                value={editForm.repository.access_token}
                onChange={(e) =>
                  setEditForm((prev) => ({
                    ...prev,
                    repository: { ...prev.repository, access_token: e.target.value },
                  }))
                }
                placeholder="ghp_xxxxxxxxxxxx"
                autoComplete="off"
                className={inputClasses}
              />
              <p className="mt-2 font-mono text-[10px] text-gray-600">
                Leave empty to keep the current token
              </p>
            </div>
          </div>
        );
      case "scanners":
        return (
          <div className="space-y-5">
            <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
              {SCANNER_OPTIONS.map((scanner) => {
                const enabled = editForm.scan_config.enabled_scanners.includes(scanner.value);
                return (
                  <button
                    key={scanner.value}
                    type="button"
                    onClick={() => onToggleScanner(scanner.value)}
                    className={`rounded-onyx border p-4 text-left transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400/40 ${
                      enabled
                        ? "border-brass-500/40 bg-brass-500/[0.07]"
                        : "border-gray-800 bg-[#0b0c0d] hover:border-gray-700"
                    }`}
                  >
                    <div className="mb-1 flex items-center justify-between">
                      <span
                        className={`text-sm font-medium ${enabled ? "text-brass-200" : "text-white"}`}
                      >
                        {scanner.label}
                      </span>
                      {enabled && <CheckCircleIcon className="h-4 w-4 text-brass-400" />}
                    </div>
                    <p className="text-xs text-gray-500">{scanner.description}</p>
                  </button>
                );
              })}
            </div>
            <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
              <label className="flex cursor-pointer items-start gap-3 rounded-onyx border border-gray-800 bg-[#0b0c0d] p-4 transition-colors hover:border-gray-700">
                <input
                  type="checkbox"
                  checked={editForm.scan_config.auto_scan_on_push}
                  onChange={(e) =>
                    setEditForm((prev) => ({
                      ...prev,
                      scan_config: { ...prev.scan_config, auto_scan_on_push: e.target.checked },
                    }))
                  }
                  className="mt-0.5 h-4 w-4 rounded border-gray-700 bg-[#0e1011] accent-brass-400 focus:ring-brass-400 focus:ring-offset-0"
                />
                <div>
                  <p className="text-sm text-white">Auto-scan on push</p>
                  <p className="mt-0.5 text-xs text-gray-500">
                    Scan automatically when code is pushed
                  </p>
                </div>
              </label>
              <label className="flex cursor-pointer items-start gap-3 rounded-onyx border border-gray-800 bg-[#0b0c0d] p-4 transition-colors hover:border-gray-700">
                <input
                  type="checkbox"
                  checked={editForm.scan_config.fail_on_critical}
                  onChange={(e) =>
                    setEditForm((prev) => ({
                      ...prev,
                      scan_config: { ...prev.scan_config, fail_on_critical: e.target.checked },
                    }))
                  }
                  className="mt-0.5 h-4 w-4 rounded border-gray-700 bg-[#0e1011] accent-brass-400 focus:ring-brass-400 focus:ring-offset-0"
                />
                <div>
                  <p className="text-sm text-white">Fail on critical</p>
                  <p className="mt-0.5 text-xs text-gray-500">
                    Mark the scan failed if critical issues are found
                  </p>
                </div>
              </label>
            </div>
            <div>
              <label className={labelClasses}>Scan timeout (minutes)</label>
              <input
                type="number"
                min="5"
                max="180"
                value={editForm.scan_config.scan_timeout_minutes}
                onChange={(e) =>
                  setEditForm((prev) => ({
                    ...prev,
                    scan_config: {
                      ...prev.scan_config,
                      scan_timeout_minutes: parseInt(e.target.value) || 60,
                    },
                  }))
                }
                className={`${inputClasses} md:w-48`}
              />
            </div>
          </div>
        );
      case "tags":
        return (
          <div className="space-y-5">
            <div className="flex items-center gap-2">
              <input
                type="text"
                value={tagInput}
                onChange={(e) => setTagInput(e.target.value)}
                onKeyDown={(e) => e.key === "Enter" && (e.preventDefault(), onAddTag())}
                placeholder="Type a tag and press Enter..."
                className={`${inputClasses} flex-1`}
              />
              <Button type="button" onClick={onAddTag}>
                Add
              </Button>
            </div>
            {editForm.tags.length > 0 ? (
              <div className="flex flex-wrap gap-2">
                {editForm.tags.map((tag) => (
                  <span
                    key={tag}
                    className="flex items-center gap-2 rounded-full border border-gray-800 bg-[#0b0c0d] px-3 py-1 text-sm text-gray-300"
                  >
                    <span>{tag}</span>
                    <button
                      type="button"
                      onClick={() => onRemoveTag(tag)}
                      aria-label={`Remove ${tag}`}
                      className="text-gray-600 transition-colors hover:text-white focus:outline-none focus-visible:ring-1 focus-visible:ring-brass-400"
                    >
                      <XMarkIcon className="h-3.5 w-3.5" />
                    </button>
                  </span>
                ))}
              </div>
            ) : (
              <p className="font-mono text-[10px] uppercase tracking-eyebrow text-gray-600">
                No tags yet
              </p>
            )}
          </div>
        );
      default:
        return null;
    }
  };

  return (
    <Modal size="xl" isOpen={isOpen} onClose={onClose}>
      <div className="mb-6 flex items-start justify-between">
        <div className="flex items-center gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-onyx border border-brass-500/25 bg-brass-500/[0.07]">
            <PencilIcon className="h-5 w-5 text-brass-300" />
          </div>
          <div>
            <h2 className="font-display text-2xl text-white">Edit Project</h2>
            <p className="text-sm text-gray-500">Update your project configuration</p>
          </div>
        </div>
        <button
          onClick={onClose}
          aria-label="Close"
          className="rounded-onyx p-2 text-gray-500 transition-colors hover:bg-white/[0.04] hover:text-white focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400/40"
        >
          <XMarkIcon className="h-5 w-5" />
        </button>
      </div>

      <div className="mb-6 flex gap-1 overflow-x-auto border-b border-gray-800/80">
        {TABS.map((tab) => (
          <button
            key={tab.id}
            type="button"
            onClick={() => setActiveTab(tab.id)}
            className={`flex items-center gap-2 whitespace-nowrap border-b-2 px-4 py-2.5 text-sm transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-brass-400/40 ${
              activeTab === tab.id
                ? "border-brass-400 text-brass-300"
                : "border-transparent text-gray-500 hover:text-gray-200"
            }`}
          >
            <tab.icon className="h-4 w-4" />
            <span>{tab.label}</span>
          </button>
        ))}
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-5">
        <div className="lg:col-span-3">
          <form id="edit-project-form" onSubmit={onSubmit} className="space-y-6">
            <AnimatePresence mode="wait">
              <motion.div
                key={activeTab}
                initial={{ opacity: 0, x: 8 }}
                animate={{ opacity: 1, x: 0 }}
                exit={{ opacity: 0, x: -8 }}
                transition={{ duration: 0.15 }}
              >
                {renderTab()}
              </motion.div>
            </AnimatePresence>
          </form>
        </div>
        <div className="lg:col-span-2">
          <div className="sticky top-0">
            <LivePreviewCard editForm={editForm} />
          </div>
        </div>
      </div>

      <div className="mt-6 flex justify-end gap-3 border-t border-gray-800/80 pt-6">
        <Button type="button" variant="ghost" onClick={onClose}>
          Cancel
        </Button>
        <Button type="submit" form="edit-project-form" isLoading={isPending}>
          {isPending ? "Saving..." : "Save Changes"}
        </Button>
      </div>
    </Modal>
  );
};

export default EditProjectModal;
