import { useEffect, useState } from "react";
import { CheckCircleIcon, ExclamationTriangleIcon } from "@heroicons/react/24/outline";
import toast from "react-hot-toast";
import { getApiErrorMessage, jiraAPI } from "../../services/api";
import { Button } from "../ui/StyleComponents";
import SettingCard from "./SettingCard";

const INPUT_CLASS =
  "w-full rounded-onyx border border-gray-800 bg-[#0b0c0d] px-3 py-2 text-sm text-white placeholder-gray-600 focus:border-brass-400/50 focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400/30";

const EMPTY_FORM = {
  site_url: "",
  email: "",
  api_token: "",
  default_project_key: "",
  default_issue_type: "Task",
};

const JiraCard = () => {
  const [connection, setConnection] = useState(null);
  const [form, setForm] = useState(EMPTY_FORM);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [testing, setTesting] = useState(false);
  const [disconnecting, setDisconnecting] = useState(false);
  const [status, setStatus] = useState(null);
  const [error, setError] = useState(null);

  useEffect(() => {
    let active = true;
    jiraAPI
      .getConnection()
      .then((data) => {
        if (!active) return;
        setConnection(data?.connected ? data : null);
        setForm((current) => ({
          ...current,
          site_url: data?.site_url ?? "",
          email: data?.email ?? "",
          default_project_key: data?.default_project_key ?? "",
          default_issue_type: data?.default_issue_type ?? "Task",
        }));
      })
      .catch((err) => {
        if (active) setError(getApiErrorMessage(err, "Could not load Jira connection"));
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, []);

  const updateField = (field) => (event) => {
    setForm((current) => ({ ...current, [field]: event.target.value }));
  };

  const savedProjectKey = connection?.default_project_key ?? "";
  const savedIssueType = connection?.default_issue_type || "Task";
  const formChanged =
    Boolean(connection) &&
    (form.site_url.trim() !== (connection.site_url ?? "") ||
      form.email.trim() !== (connection.email ?? "") ||
      form.api_token.trim() !== "" ||
      form.default_project_key.trim() !== savedProjectKey ||
      (form.default_issue_type.trim() || "Task") !== savedIssueType);

  const handleSave = async (event) => {
    event.preventDefault();
    setError(null);
    setStatus(null);

    const siteUrl = form.site_url.trim();
    const email = form.email.trim();
    const token = form.api_token.trim();
    if (!siteUrl || !email) {
      setError("Site URL and account email are required.");
      return;
    }
    if (!connection && !token) {
      setError("An API token is required to connect.");
      return;
    }

    setSaving(true);
    try {
      const payload = {
        site_url: siteUrl,
        email,
        default_project_key: form.default_project_key.trim() || null,
        default_issue_type: form.default_issue_type.trim() || "Task",
      };
      if (token) payload.api_token = token;
      const saved = await jiraAPI.saveConnection(payload);
      setConnection(saved);
      setForm({
        site_url: saved?.site_url ?? siteUrl,
        email: saved?.email ?? email,
        api_token: "",
        default_project_key: saved?.default_project_key ?? "",
        default_issue_type: saved?.default_issue_type || "Task",
      });
      setStatus("Jira connection saved.");
      toast.success("Jira connection saved");
    } catch (err) {
      setError(getApiErrorMessage(err, "Could not save Jira connection"));
    } finally {
      setSaving(false);
    }
  };

  const handleTest = async () => {
    setError(null);
    setStatus(null);
    setTesting(true);
    try {
      const identity = await jiraAPI.testConnection();
      setConnection((current) => ({
        ...(current || {}),
        site_url: identity.site_url ?? current?.site_url,
        last_verified_at: identity.last_verified_at ?? null,
        last_verified_status: identity.last_verified_status ?? null,
      }));
      setStatus(`Connected as ${identity.display_name || identity.email || "Jira user"}.`);
    } catch (err) {
      setError(getApiErrorMessage(err, "Jira connection test failed"));
    } finally {
      setTesting(false);
    }
  };

  const handleDisconnect = async () => {
    if (testing || saving) return;
    if (!window.confirm("Disconnect your Jira account from ONYX?")) return;
    setError(null);
    setStatus(null);
    setDisconnecting(true);
    try {
      await jiraAPI.deleteConnection();
      setConnection(null);
      setForm(EMPTY_FORM);
      setStatus("Jira disconnected.");
      toast.success("Jira disconnected");
    } catch (err) {
      setError(getApiErrorMessage(err, "Could not disconnect Jira"));
    } finally {
      setDisconnecting(false);
    }
  };

  return (
    <SettingCard
      title="Jira"
      description="Connect your own Jira account to create issues from findings. Token use is user-initiated only."
    >
      <div className="w-full max-w-lg space-y-3">
        {loading ? (
          <p className="text-sm text-gray-500">Loading Jira status...</p>
        ) : (
          <form className="space-y-3" onSubmit={handleSave}>
            <div className="flex flex-wrap items-center gap-2 text-sm">
              {connection ? (
                <span className="inline-flex items-center gap-1.5 text-green-400">
                  <CheckCircleIcon className="h-4 w-4" />
                  Connected
                  <span className="font-mono text-xs text-gray-500">{connection.site_url}</span>
                </span>
              ) : (
                <span className="inline-flex items-center gap-1.5 text-brass-300">
                  <ExclamationTriangleIcon className="h-4 w-4" />
                  Not connected
                </span>
              )}
              {connection && (
                <span className="font-mono text-xs text-gray-500">
                  API token: {connection.token_hint || "********"}
                </span>
              )}
            </div>

            <div>
              <label
                htmlFor="jira-site-url"
                className="mb-1 block font-mono text-[10px] uppercase tracking-eyebrow text-gray-600"
              >
                Jira site URL
              </label>
              <input
                id="jira-site-url"
                type="url"
                value={form.site_url}
                onChange={updateField("site_url")}
                placeholder="https://acme.atlassian.net"
                className={INPUT_CLASS}
                autoComplete="off"
              />
            </div>

            <div>
              <label
                htmlFor="jira-email"
                className="mb-1 block font-mono text-[10px] uppercase tracking-eyebrow text-gray-600"
              >
                Account email
              </label>
              <input
                id="jira-email"
                type="email"
                value={form.email}
                onChange={updateField("email")}
                placeholder="security@example.com"
                className={INPUT_CLASS}
                autoComplete="email"
              />
            </div>

            <div>
              <label
                htmlFor="jira-token"
                className="mb-1 block font-mono text-[10px] uppercase tracking-eyebrow text-gray-600"
              >
                API token
              </label>
              <input
                id="jira-token"
                type="password"
                value={form.api_token}
                onChange={updateField("api_token")}
                placeholder={
                  connection ? "Leave blank to keep the current token" : "Jira API token"
                }
                className={INPUT_CLASS}
                autoComplete="new-password"
              />
              <p className="mt-1 text-[11px] leading-relaxed text-gray-500">
                Create a token at id.atlassian.com. It is encrypted before storage and never
                returned by the API.
              </p>
            </div>

            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <div>
                <label
                  htmlFor="jira-project-key"
                  className="mb-1 block font-mono text-[10px] uppercase tracking-eyebrow text-gray-600"
                >
                  Default project key
                </label>
                <input
                  id="jira-project-key"
                  type="text"
                  value={form.default_project_key}
                  onChange={updateField("default_project_key")}
                  placeholder="SEC"
                  className={INPUT_CLASS}
                  autoComplete="off"
                />
              </div>
              <div>
                <label
                  htmlFor="jira-issue-type"
                  className="mb-1 block font-mono text-[10px] uppercase tracking-eyebrow text-gray-600"
                >
                  Default issue type
                </label>
                <input
                  id="jira-issue-type"
                  type="text"
                  value={form.default_issue_type}
                  onChange={updateField("default_issue_type")}
                  placeholder="Task"
                  className={INPUT_CLASS}
                  autoComplete="off"
                />
              </div>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <Button
                type="submit"
                size="sm"
                isLoading={saving}
                disabled={testing || disconnecting}
              >
                Save connection
              </Button>
              <Button
                variant="secondary"
                size="sm"
                onClick={handleTest}
                disabled={!connection || formChanged || testing || disconnecting}
                isLoading={testing}
                title={formChanged ? "Save your changes before testing the connection" : undefined}
              >
                Test connection
              </Button>
              {connection && (
                <Button
                  variant="danger"
                  size="sm"
                  onClick={handleDisconnect}
                  isLoading={disconnecting}
                  disabled={testing || saving}
                >
                  Disconnect
                </Button>
              )}
            </div>

            {connection?.last_verified_at && (
              <p className="font-mono text-[11px] text-gray-500">
                Last verified: {new Date(connection.last_verified_at).toLocaleString()}
                {connection.last_verified_status === "failed" ? " (failed)" : ""}
              </p>
            )}

            {status && (
              <p role="status" className="text-xs text-green-400">
                {status}
              </p>
            )}
            {error && (
              <p role="alert" className="text-xs text-red-400">
                {error}
              </p>
            )}
          </form>
        )}
      </div>
    </SettingCard>
  );
};

export default JiraCard;
