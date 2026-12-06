import { useState, useRef, useEffect } from "react";
import { motion, AnimatePresence } from "framer-motion";
import {
  ArrowDownTrayIcon,
  PrinterIcon,
  DocumentTextIcon,
  ChevronDownIcon,
  DocumentArrowDownIcon,
} from "@heroicons/react/24/outline";
import toast from "react-hot-toast";

// eslint-disable-next-line react-refresh/only-export-components
export const downloadReport = async (format = "json", reportId) => {
  try {
    toast.loading("Preparing download...", { id: "download" });

    const token = localStorage.getItem("access_token");
    const API_BASE_URL = import.meta.env.DEV
      ? "http://127.0.0.1:8000/api"
      : import.meta.env.VITE_API_URL || import.meta.env.VITE_API_BASE_URL || "/api";

    const response = await fetch(`${API_BASE_URL}/reports/${reportId}/download?format=${format}`, {
      headers: {
        Authorization: token ? `Bearer ${token}` : "",
      },
    });

    if (!response.ok) {
      if (response.status === 401) throw new Error("Authentication required. Please log in again.");
      if (response.status === 403) throw new Error("Access denied to this report.");
      throw new Error("Download failed");
    }

    const blob = await response.blob();
    const url = window.URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    const extension = format === "csv" ? "csv" : "json";
    a.download = `security-report-${reportId}.${extension}`;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    window.URL.revokeObjectURL(url);

    toast.success("Download completed!", { id: "download" });
  } catch (error) {
    toast.error(error.message || "Failed to download report. Please try again.", {
      id: "download",
    });
  }
};

// eslint-disable-next-line react-refresh/only-export-components
export const printReport = () => {
  window.print();
};

const menuItems = [
  { label: "PDF Report", icon: DocumentArrowDownIcon, action: "pdf", shortcut: "⌘P" },
  { label: "JSON Data", icon: DocumentTextIcon, action: "json", shortcut: "⌘J" },
  { label: "CSV Spreadsheet", icon: DocumentTextIcon, action: "csv", shortcut: "⌘C" },
  { label: "Print Report", icon: PrinterIcon, action: "print", shortcut: "⌘↑" },
];

export const ExportDropdown = ({ reportId, onGeneratePDF, isGenerating }) => {
  const [isOpen, setIsOpen] = useState(false);
  const dropdownRef = useRef(null);

  useEffect(() => {
    const handleClickOutside = (e) => {
      if (dropdownRef.current && !dropdownRef.current.contains(e.target)) {
        setIsOpen(false);
      }
    };
    document.addEventListener("mousedown", handleClickOutside);
    return () => document.removeEventListener("mousedown", handleClickOutside);
  }, []);

  const handleAction = (action) => {
    setIsOpen(false);
    if (action === "print") {
      printReport();
    } else if (action === "pdf") {
      onGeneratePDF();
    } else {
      downloadReport(action, reportId);
    }
  };

  return (
    <div className="relative" ref={dropdownRef}>
      <button
        onClick={() => setIsOpen(!isOpen)}
        aria-haspopup="true"
        aria-expanded={isOpen}
        className="inline-flex items-center gap-2 rounded-onyx border border-gray-800 bg-[#0b0c0d] px-4 py-2 text-sm font-medium text-gray-200 transition-colors hover:border-gray-700 hover:text-white focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400/40 focus-visible:ring-offset-2 focus-visible:ring-offset-[#0b0c0d]"
      >
        <ArrowDownTrayIcon className="h-4 w-4 text-brass-300" />
        Export
        <ChevronDownIcon
          className={`h-3 w-3 text-gray-500 transition-transform duration-200 ${
            isOpen ? "rotate-180" : ""
          }`}
        />
      </button>

      <AnimatePresence>
        {isOpen && (
          <motion.div
            initial={{ opacity: 0, y: -6 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: -6 }}
            transition={{ duration: 0.15, ease: "easeOut" }}
            className="absolute right-0 z-50 mt-2 w-52 overflow-hidden rounded-onyx border border-gray-800 bg-[#0e1011] shadow-panel"
            role="menu"
          >
            <div className="p-1.5">
              {menuItems.map((item) => {
                const Icon = item.icon;
                const isPDF = item.action === "pdf";
                return (
                  <button
                    key={item.action}
                    onClick={() => handleAction(item.action)}
                    disabled={isPDF && isGenerating}
                    role="menuitem"
                    className="flex w-full items-center gap-3 rounded-onyx px-3 py-2 text-sm text-gray-300 transition-colors hover:bg-white/[0.04] hover:text-white focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400/40 disabled:cursor-not-allowed disabled:opacity-40"
                  >
                    <div className="rounded border border-gray-800 bg-[#0b0c0d] p-1">
                      <Icon className="h-3.5 w-3.5 text-brass-300" />
                    </div>
                    <span className="flex-1 text-left">
                      {isPDF && isGenerating ? "Generating..." : item.label}
                    </span>
                    {item.shortcut && (
                      <span className="font-mono text-[9px] text-gray-600">{item.shortcut}</span>
                    )}
                  </button>
                );
              })}
            </div>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
};
