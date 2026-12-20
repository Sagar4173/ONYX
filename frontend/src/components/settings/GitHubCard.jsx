import { useState } from "react";
import {
  ArrowPathIcon,
  ArrowTopRightOnSquareIcon,
  CheckCircleIcon,
  ExclamationTriangleIcon,
  UserCircleIcon,
} from "@heroicons/react/24/outline";
import toast from "react-hot-toast";
import { getApiErrorMessage } from "../../services/api";
import { useGitHubIntegration } from "../../hooks/useGitHubIntegration";
import { GITHUB_SCOPE_DISCLOSURE } from "../../utils/githubIntegration";
import { Button, ConfirmDialog } from "../ui/StyleComponents";
import SettingCard from "./SettingCard";

const STATUS_CLASS =
  "rounded-onyx border border-gray-800/80 bg-[#0b0c0d] px-3.5 py-3 text-sm leading-relaxed text-gray-400";
const GITHUB_MANAGE_URL = "https://github.com/settings/applications";
const READ_ONLY_NOTE =
  "ONYX uses this connection only to inspect and read repositories, never to push or change them.";
const REMOTE_REVOKED_COPY = "GitHub disconnected and ONYX's access was revoked at GitHub.";
const LOCAL_ONLY_COPY =
  "GitHub disconnected in ONYX. ONYX could not reach GitHub to revoke its grant; remove ONYX in your GitHub settings if you want immediate remote revocation.";

function formatConnectedOn(value) {
  if (!value) return null;
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return null;
  return date.toISOString().slice(0, 10);
}

function AccountIdentity({ connection }) {
  return (
    <div className="flex items-center gap-2.5">
      {connection?.avatar_url ? (
        <img
          src={connection.avatar_url}
          alt=""
          className="h-8 w-8 rounded-full border border-gray-800"
        />
      ) : (
        <UserCircleIcon className="h-8 w-8 text-gray-600" aria-hidden="true" />
      )}
      <div className="min-w-0">
        <p className="truncate text-sm font-medium text-white">
          {connection?.login || "GitHub account"}
        </p>
        <p className="font-mono text-[10px] uppercase tracking-eyebrow text-gray-600">
          GitHub account
        </p>
      </div>
    </div>
  );
}

const GitHubCard = ({ returnTo = "/settings?tab=api" }) => {
  const integration = useGitHubIntegration();
  const state = integration?.state || "loading";
  const connection = integration?.connection || null;
  const dependentProjects = integration?.dependentProjects || [];
  const connectMutation = integration?.connectMutation;
  const disconnectMutation = integration?.disconnectMutation;

  const [showDisconnectDialog, setShowDisconnectDialog] = useState(false);
  const [disconnectNotice, setDisconnectNotice] = useState(null);
  const [disconnectError, setDisconnectError] = useState(null);

  const startConnect = () => connectMutation?.mutate?.(returnTo);
  const connectError =
    connectMutation?.isError && connectMutation?.error
      ? getApiErrorMessage(connectMutation.error, "Could not start GitHub connection.")
      : null;

  const handleConfirmDisconnect = async () => {
    setDisconnectError(null);
    setDisconnectNotice(null);
    try {
      const result = await disconnectMutation?.mutateAsync?.(true);
      if (result?.remote_revoked) {
        setDisconnectNotice({ tone: "success", message: REMOTE_REVOKED_COPY });
        toast.success("GitHub disconnected.");
        return;
      }
      setDisconnectNotice({ tone: "warning", message: LOCAL_ONLY_COPY });
      toast("GitHub disconnected locally. Revoke ONYX in GitHub settings if needed.");
    } catch (error) {
      const message = getApiErrorMessage(error, "Could not disconnect GitHub.");
      setDisconnectError(message);
      toast.error(message);
    }
  };

  const connectedOn = formatConnectedOn(connection?.connected_at);
  const scopes = Array.isArray(connection?.scopes) ? connection.scopes : [];

  return (
    <SettingCard
      title="GitHub"
      description="Connect a GitHub account to browse repositories and inspect private repository access. ONYX never asks for your GitHub password or stores OAuth tokens in the browser."
    >
      <div className="w-full max-w-lg space-y-3">
        {state === "loading" && (
          <p role="status" className={STATUS_CLASS}>
            Checking GitHub connection...
          </p>
        )}

        {state === "unconfigured" && (
          <p className={STATUS_CLASS}>
            GitHub connection is not configured on this server. Enter repository URLs and access
            tokens manually.
          </p>
        )}

        {state === "disconnected" && (
          <>
            <p className={STATUS_CLASS}>{GITHUB_SCOPE_DISCLOSURE}</p>
            <Button
              type="button"
              variant="secondary"
              size="sm"
              onClick={startConnect}
              isLoading={Boolean(connectMutation?.isPending)}
              leftIcon={<ArrowPathIcon className="h-4 w-4" />}
            >
              Connect GitHub
            </Button>
          </>
        )}

        {connectError && (
          <p role="alert" className="text-sm text-red-300">
            {connectError}
          </p>
        )}

        {state === "connected" && (
          <>
            <div className={STATUS_CLASS}>
              <AccountIdentity connection={connection} />
              <div className="mt-3 space-y-1 text-xs text-gray-500">
                {connectedOn && (
                  <p>
                    Connected on{" "}
                    <time dateTime={connection.connected_at} className="font-mono text-gray-400">
                      {connectedOn}
                    </time>
                  </p>
                )}
                <p>
                  Granted scopes:{" "}
                  <span className="font-mono text-gray-400">
                    {scopes.length > 0 ? scopes.join(", ") : "none reported"}
                  </span>
                </p>
              </div>
            </div>
            <p className="text-xs leading-relaxed text-gray-500">{READ_ONLY_NOTE}</p>
            <a
              href={GITHUB_MANAGE_URL}
              target="_blank"
              rel="noopener noreferrer"
              className="inline-flex items-center gap-1.5 text-xs font-medium text-brass-300 underline decoration-brass-400/50 underline-offset-2 transition-colors hover:text-brass-200 focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400/40"
            >
              Manage access on GitHub
              <ArrowTopRightOnSquareIcon className="h-3.5 w-3.5" aria-hidden="true" />
            </a>
            <div className="flex flex-wrap items-center gap-2">
              <Button
                type="button"
                variant="danger"
                size="sm"
                onClick={() => setShowDisconnectDialog(true)}
                disabled={Boolean(disconnectMutation?.isPending)}
              >
                Disconnect GitHub
              </Button>
            </div>
          </>
        )}

        {state === "needs_reauthorization" && (
          <>
            <div className={STATUS_CLASS}>
              <AccountIdentity connection={connection} />
              <p className="mt-2 inline-flex items-center gap-1.5 text-sm text-amber-300">
                <ExclamationTriangleIcon className="h-4 w-4" aria-hidden="true" />
                Reconnect GitHub required
              </p>
              <p className="mt-1 text-xs leading-relaxed text-gray-500">
                GitHub access expired or was revoked. Reconnect to browse and inspect repositories
                again; projects using this connection will ask for reconnection or a project access
                token.
              </p>
              {connectedOn && (
                <p className="mt-2 text-xs text-gray-500">
                  Connected on{" "}
                  <time dateTime={connection.connected_at} className="font-mono text-gray-400">
                    {connectedOn}
                  </time>
                </p>
              )}
              <p className="mt-1 text-xs text-gray-500">
                Granted scopes:{" "}
                <span className="font-mono text-gray-400">
                  {scopes.length > 0 ? scopes.join(", ") : "none reported"}
                </span>
              </p>
            </div>
            <p className="text-xs leading-relaxed text-gray-500">{READ_ONLY_NOTE}</p>
            <div className="flex flex-wrap items-center gap-2">
              <Button
                type="button"
                variant="secondary"
                size="sm"
                onClick={startConnect}
                isLoading={Boolean(connectMutation?.isPending)}
                leftIcon={<ArrowPathIcon className="h-4 w-4" />}
              >
                Reconnect GitHub
              </Button>
              <Button
                type="button"
                variant="danger"
                size="sm"
                onClick={() => setShowDisconnectDialog(true)}
                disabled={Boolean(disconnectMutation?.isPending)}
              >
                Disconnect GitHub
              </Button>
            </div>
          </>
        )}

        {disconnectNotice && (
          <p
            role="status"
            className={`rounded-onyx border px-3.5 py-3 text-xs leading-relaxed ${
              disconnectNotice.tone === "success"
                ? "border-green-500/25 bg-green-500/[0.06] text-green-300"
                : "border-amber-500/25 bg-amber-500/[0.06] text-amber-200"
            }`}
          >
            {disconnectNotice.message}
          </p>
        )}
        {disconnectError && (
          <p role="alert" className="text-sm text-red-300">
            {disconnectError}
          </p>
        )}
        {state === "connected" && !disconnectNotice && (
          <p className="text-xs leading-relaxed text-gray-500">
            <CheckCircleIcon
              className="mr-1 inline h-3.5 w-3.5 text-green-400"
              aria-hidden="true"
            />
            Repository browsing and read-only inspection are available from New Project and project
            Settings.
          </p>
        )}

        <ConfirmDialog
          isOpen={showDisconnectDialog}
          onClose={() => setShowDisconnectDialog(false)}
          onConfirm={handleConfirmDisconnect}
          title="Disconnect GitHub"
          message="Disconnecting removes ONYX's stored GitHub tokens and stops repository browsing through this connection."
          confirmLabel="Disconnect GitHub"
        >
          {dependentProjects.length > 0 ? (
            <div className="rounded-onyx border border-gray-800 bg-[#0b0c0d] p-3">
              <p className="font-mono text-[10px] uppercase tracking-eyebrow text-gray-500">
                Projects using this connection
              </p>
              <ul className="mt-2 list-disc space-y-1 pl-5 text-sm text-gray-300">
                {dependentProjects.map((project) => (
                  <li key={project.id || project.name}>{project.name}</li>
                ))}
              </ul>
              <p className="mt-2 text-xs leading-relaxed text-gray-500">
                These projects stay configured and will show that GitHub must be reconnected or a
                project access token supplied.
              </p>
            </div>
          ) : (
            <p className="text-xs leading-relaxed text-gray-500">
              No projects are using this connection right now.
            </p>
          )}
        </ConfirmDialog>
      </div>
    </SettingCard>
  );
};

export default GitHubCard;
