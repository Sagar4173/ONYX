import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { ArrowTopRightOnSquareIcon } from "@heroicons/react/24/outline";
import toast from "react-hot-toast";
import { getApiErrorMessage, jiraAPI } from "../../services/api";
import { Button } from "../ui/StyleComponents";

const INPUT_CLASS =
  "w-full rounded-onyx border border-gray-800 bg-[#0b0c0d] px-3 py-2 text-sm text-white placeholder-gray-600 focus:border-brass-400/50 focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400/30";

export function JiraIssueCard({ scanId, findingId }) {
  const [connection, setConnection] = useState(null);
  const [connectionChecked, setConnectionChecked] = useState(false);
  const [issues, setIssues] = useState([]);
  const [projectKey, setProjectKey] = useState("");
  const [issueType, setIssueType] = useState("Task");
  const [loading, setLoading] = useState(true);
  const [creating, setCreating] = useState(false);
  const [error, setError] = useState(null);
  const [issuesError, setIssuesError] = useState(null);
  const [reloadKey, setReloadKey] = useState(0);

  useEffect(() => {
    let active = true;
    setLoading(true);
    setError(null);
    setIssuesError(null);
    Promise.allSettled([jiraAPI.getConnection(), jiraAPI.getIssues({ scanId, findingId })])
      .then(([connectionResult, issuesResult]) => {
        if (!active) return;

        if (connectionResult.status === "fulfilled") {
          const connectionData = connectionResult.value;
          setConnection(connectionData?.connected ? connectionData : null);
          setConnectionChecked(true);
          setProjectKey(connectionData?.default_project_key ?? "");
          setIssueType(connectionData?.default_issue_type ?? "Task");
        } else {
          // A connection lookup failure is not the same as "not connected":
          // keep the connect prompt hidden instead of misleading the user.
          setConnection(null);
          setConnectionChecked(false);
          setError(getApiErrorMessage(connectionResult.reason, "Could not load Jira connection"));
        }

        if (issuesResult.status === "fulfilled") {
          setIssues(issuesResult.value?.issues ?? []);
        } else {
          setIssues([]);
          setIssuesError(
            getApiErrorMessage(issuesResult.reason, "Could not load linked Jira issues")
          );
        }
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [scanId, findingId, reloadKey]);

  const handleRetry = useCallback(() => {
    setReloadKey((current) => current + 1);
  }, []);

  const handleCreate = async () => {
    setError(null);
    setCreating(true);
    try {
      const issue = await jiraAPI.createIssue({
        scan_id: scanId,
        finding_id: findingId,
        project_key: projectKey.trim() || undefined,
        issue_type: issueType.trim() || undefined,
      });
      setIssues((current) => {
        if (current.some((item) => item.issue_key === issue.issue_key)) {
          return current;
        }
        return [
          {
            issue_key: issue.issue_key,
            issue_url: issue.issue_url,
            project_key: issue.project_key || projectKey.trim().toUpperCase(),
            created_at: issue.created_at ?? null,
          },
          ...current,
        ];
      });
      if (issue.created === false) {
        toast(`Already linked as ${issue.issue_key}`);
      } else {
        toast.success(`Created ${issue.issue_key}`);
      }
    } catch (err) {
      setError(getApiErrorMessage(err, "Could not create Jira issue"));
    } finally {
      setCreating(false);
    }
  };

  return (
    <div className="rounded-onyx border border-gray-800/80 bg-[#0e1011] p-4">
      <div className="mb-1 flex items-center justify-between gap-2">
        <h2 className="font-mono text-xs uppercase tracking-wider text-white">Jira</h2>
      </div>
      <p className="mb-3 text-xs leading-relaxed text-gray-500">
        Create a Jira issue from this finding. Nothing is filed automatically.
      </p>

      {loading ? (
        <p className="text-xs text-gray-500">Loading Jira status...</p>
      ) : (
        <div className="space-y-3">
          {issues.length > 0 && (
            <ul className="space-y-1.5">
              {issues.map((issue) => (
                <li key={issue.issue_key}>
                  <a
                    href={issue.issue_url}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="inline-flex items-center gap-1 rounded text-sm text-brass-300 transition-colors hover:text-brass-200 focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400/40"
                  >
                    {issue.issue_key}
                    <ArrowTopRightOnSquareIcon className="h-3.5 w-3.5" />
                  </a>
                </li>
              ))}
            </ul>
          )}

          {issuesError && (
            <div className="flex items-center gap-2 text-xs text-gray-500">
              <span>{issuesError}</span>
              <Button variant="secondary" size="sm" onClick={handleRetry}>
                Retry
              </Button>
            </div>
          )}

          {!connection && connectionChecked && (
            <Link
              to="/settings?tab=api"
              className="inline-flex text-xs text-brass-300 underline-offset-2 hover:text-brass-200 hover:underline"
            >
              Connect Jira in Settings
            </Link>
          )}

          {!connection && !connectionChecked && (
            <Button variant="secondary" size="sm" onClick={handleRetry}>
              Retry Jira status
            </Button>
          )}

          {connection && issues.length === 0 && (
            <div className="space-y-2">
              <div className="grid grid-cols-2 gap-2">
                <div>
                  <label
                    htmlFor="jira-finding-project"
                    className="mb-1 block font-mono text-[10px] uppercase tracking-eyebrow text-gray-600"
                  >
                    Project key
                  </label>
                  <input
                    id="jira-finding-project"
                    type="text"
                    value={projectKey}
                    onChange={(event) => setProjectKey(event.target.value)}
                    placeholder="SEC"
                    className={INPUT_CLASS}
                    autoComplete="off"
                  />
                </div>
                <div>
                  <label
                    htmlFor="jira-finding-type"
                    className="mb-1 block font-mono text-[10px] uppercase tracking-eyebrow text-gray-600"
                  >
                    Issue type
                  </label>
                  <input
                    id="jira-finding-type"
                    type="text"
                    value={issueType}
                    onChange={(event) => setIssueType(event.target.value)}
                    placeholder="Task"
                    className={INPUT_CLASS}
                    autoComplete="off"
                  />
                </div>
              </div>
              <Button
                size="sm"
                className="w-full"
                isLoading={creating}
                disabled={!projectKey.trim()}
                onClick={handleCreate}
              >
                Create Jira issue
              </Button>
            </div>
          )}

          {error && (
            <p role="alert" className="text-xs text-red-400">
              {error}
            </p>
          )}
        </div>
      )}
    </div>
  );
}
