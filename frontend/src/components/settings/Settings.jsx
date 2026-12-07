import { useEffect, useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { motion } from "framer-motion";
import { useSearchParams } from "react-router-dom";
import {
  CogIcon,
  ShieldCheckIcon,
  BellIcon,
  ComputerDesktopIcon,
  DocumentTextIcon,
  ArrowPathIcon,
} from "@heroicons/react/24/outline";
import toast from "react-hot-toast";
import { useAuth } from "../auth";
import { PageContainer, PageHeader } from "../../layouts";
import ParticleBackground from "../projects/ParticleBackground";
import SecurityTab from "./SecurityTab";
import NotificationTab from "./NotificationTab";
import ScanningTab from "./ScanningTab";
import ApiTab from "./ApiTab";
import SystemTab from "./SystemTab";

const TABS = [
  { key: "security", label: "Security", icon: ShieldCheckIcon },
  { key: "notifications", label: "Notifications", icon: BellIcon },
  { key: "scanning", label: "Scanning", icon: CogIcon },
  { key: "api", label: "API & Integration", icon: DocumentTextIcon },
  { key: "system", label: "System", icon: ComputerDesktopIcon },
];

const contentAnim = {
  hidden: { opacity: 0, x: 10 },
  show: { opacity: 1, x: 0 },
};

const isKnownTab = (value) => TABS.some((tab) => tab.key === value);

const Settings = () => {
  const [searchParams, setSearchParams] = useSearchParams();
  const tabParam = searchParams.get("tab");
  const [activeTab, setActiveTab] = useState(isKnownTab(tabParam) ? tabParam : "security");
  const { user } = useAuth();

  useEffect(() => {
    if (tabParam && isKnownTab(tabParam) && tabParam !== activeTab) {
      setActiveTab(tabParam);
    }
  }, [tabParam, activeTab]);

  const handleTabChange = (key) => {
    setActiveTab(key);
    const nextParams = new URLSearchParams(searchParams);
    nextParams.set("tab", key);
    setSearchParams(nextParams, { replace: true });
  };

  const settingsApiUrl = `${import.meta.env.DEV ? "http://127.0.0.1:8000" : ""}/api/users/me/settings`;

  const { data: savedSettings } = useQuery({
    queryKey: ["userSettings"],
    queryFn: async () => {
      const token = localStorage.getItem("access_token");
      const response = await fetch(settingsApiUrl, {
        headers: { Authorization: token ? `Bearer ${token}` : "" },
      });
      if (!response.ok) return {};
      return response.json();
    },
  });

  const [settings, setSettings] = useState({
    security: {
      two_factor_enabled: false,
      session_timeout: 30,
      login_notifications: true,
      password_policy: {
        min_length: 8,
        require_uppercase: true,
        require_lowercase: true,
        require_numbers: true,
        require_symbols: true,
      },
    },
    notifications: {
      email_enabled: true,
      slack_enabled: false,
      teams_enabled: false,
      critical_alerts: true,
      scan_completion: true,
      new_vulnerabilities: true,
      weekly_reports: true,
    },
    scanning: {
      auto_scan_on_push: false,
      scan_timeout: 300,
      max_concurrent_scans: 3,
      enabled_scanners: ["sast", "secrets", "container", "infrastructure"],
      custom_rules_enabled: false,
    },
    api: {
      api_key: "sk-••••••••••••••••••••••••••••••••",
      rate_limit: 1000,
    },
  });

  const saveSettingsMutation = useMutation({
    mutationFn: async (settingsData) => {
      const token = localStorage.getItem("access_token");
      const response = await fetch(settingsApiUrl, {
        method: "PUT",
        headers: {
          "Content-Type": "application/json",
          Authorization: token ? `Bearer ${token}` : "",
        },
        body: JSON.stringify(settingsData),
      });
      if (!response.ok) {
        const error = await response.json();
        throw new Error(error.detail || "Failed to save settings");
      }
      return response.json();
    },
    onSuccess: () => {
      toast.success("Settings saved successfully!");
    },
    onError: (error) => {
      toast.error(error.message || "Failed to save settings");
    },
  });

  useEffect(() => {
    if (savedSettings && Object.keys(savedSettings).length > 0) {
      setSettings((prev) => ({ ...prev, ...savedSettings }));
    }
  }, [savedSettings]);

  const handleSettingChange = (category, key, value) => {
    setSettings((prev) => ({
      ...prev,
      [category]: {
        ...prev[category],
        [key]: value,
      },
    }));
  };

  const handleNestedSettingChange = (category, parentKey, key, value) => {
    setSettings((prev) => ({
      ...prev,
      [category]: {
        ...prev[category],
        [parentKey]: {
          ...prev[category][parentKey],
          [key]: value,
        },
      },
    }));
  };

  const handleSaveSettings = () => {
    saveSettingsMutation.mutate(settings);
  };

  const tabContent = {
    security: (
      <SecurityTab
        settings={settings}
        handleSettingChange={handleSettingChange}
        handleNestedSettingChange={handleNestedSettingChange}
      />
    ),
    notifications: (
      <NotificationTab settings={settings} handleSettingChange={handleSettingChange} />
    ),
    scanning: <ScanningTab settings={settings} handleSettingChange={handleSettingChange} />,
    api: <ApiTab user={user} />,
    system: <SystemTab user={user} />,
  };

  return (
    <div className="relative min-h-screen">
      <ParticleBackground />
      <PageContainer>
        <div className="max-w-7xl mx-auto relative z-10">
          <PageHeader
            title="Settings"
            description="Manage your account preferences and platform configuration"
            icon={CogIcon}
            breadcrumb={["Settings"]}
          />
          <div className="flex flex-col gap-6 lg:flex-row lg:gap-8">
            <div className="flex-shrink-0 lg:w-64">
              <div className="sticky top-8 rounded-panel border border-gray-800/80 bg-[#0e1011] p-2">
                <nav className="space-y-1">
                  {TABS.map((tab) => {
                    const Icon = tab.icon;
                    const active = activeTab === tab.key;
                    return (
                      <button
                        key={tab.key}
                        onClick={() => handleTabChange(tab.key)}
                        className={`relative flex w-full items-center gap-3 rounded-onyx px-3 py-2.5 text-left text-sm font-medium transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400/40 ${
                          active ? "text-brass-200" : "text-gray-400 hover:text-gray-200"
                        }`}
                      >
                        {active && (
                          <motion.span
                            layoutId="tab-indicator"
                            className="absolute inset-0 rounded-onyx border border-brass-500/25 bg-brass-500/[0.07]"
                            initial={false}
                            transition={{ type: "spring", stiffness: 500, damping: 30 }}
                          />
                        )}
                        <span className="relative z-10 flex items-center gap-3">
                          <Icon
                            className={`h-4 w-4 ${active ? "text-brass-300" : "text-gray-500"}`}
                          />
                          <span>{tab.label}</span>
                        </span>
                      </button>
                    );
                  })}
                </nav>
              </div>
              <button
                onClick={handleSaveSettings}
                disabled={saveSettingsMutation.isPending}
                className="mt-4 inline-flex w-full items-center justify-center gap-2 rounded-onyx bg-brass-400 px-4 py-2.5 text-sm font-semibold text-gray-950 transition-colors hover:bg-brass-300 disabled:cursor-not-allowed disabled:opacity-50 focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400/40 focus-visible:ring-offset-2 focus-visible:ring-offset-[#0b0c0d]"
              >
                {saveSettingsMutation.isPending ? (
                  <>
                    <ArrowPathIcon className="h-4 w-4 animate-spin" /> Saving...
                  </>
                ) : (
                  "Save Settings"
                )}
              </button>
            </div>
            <div className="min-w-0 flex-1">
              <section className="rounded-panel border border-gray-800/80 bg-[#0e1011] p-5 sm:p-6">
                <motion.div
                  key={activeTab}
                  variants={contentAnim}
                  initial="hidden"
                  animate="show"
                  transition={{ duration: 0.2 }}
                >
                  {tabContent[activeTab]}
                </motion.div>
              </section>
            </div>
          </div>
        </div>
      </PageContainer>
    </div>
  );
};

export default Settings;
