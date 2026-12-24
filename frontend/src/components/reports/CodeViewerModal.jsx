import { useEffect } from "react";
import { useQuery } from "@tanstack/react-query";
import { XMarkIcon, CodeBracketIcon, ArrowTopRightOnSquareIcon } from "@heroicons/react/24/outline";
import { reportsAPI } from "../../services/api";

function buildFallbackContext({ fallbackContext, fallbackSnippet, filePath, lineNumber }) {
  if (fallbackContext?.lines?.length) {
    return {
      available: true,
      source: "captured_context",
      start_line: fallbackContext.start_line,
      end_line: fallbackContext.end_line,
      lines: fallbackContext.lines,
    };
  }
  if (fallbackSnippet) {
    return {
      available: true,
      source: "snippet",
      start_line: lineNumber || 1,
      end_line: lineNumber || 1,
      lines: [{ number: lineNumber || 1, text: fallbackSnippet }],
    };
  }
  return {
    available: false,
    source: "none",
    file_path: filePath,
    line_number: lineNumber,
    message: "Source context was not captured for this finding.",
    lines: [],
  };
}

/**
 * CodeViewerModal — shows the captured, secret-scrubbed code excerpt for a
 * finding. The full path and line are always visible; context is loaded from
 * the report's authorized code endpoint when available.
 */
export default function CodeViewerModal({
  open,
  onClose,
  reportId,
  findingId,
  filePath,
  lineNumber,
  sourceUrl = null,
  fallbackSnippet = "",
  fallbackContext = null,
}) {
  const {
    data: remoteContext,
    isLoading,
    isError,
  } = useQuery({
    queryKey: ["finding-code", reportId, findingId],
    queryFn: async () => {
      if (typeof reportsAPI?.getFindingCode !== "function") return null;
      return reportsAPI.getFindingCode(reportId, findingId);
    },
    enabled: Boolean(open && reportId && findingId),
    retry: false,
    staleTime: 5 * 60 * 1000,
  });

  useEffect(() => {
    if (!open) return undefined;
    const handler = (event) => {
      if (event.key === "Escape") onClose?.();
    };
    document.addEventListener("keydown", handler);
    return () => document.removeEventListener("keydown", handler);
  }, [open, onClose]);

  if (!open) return null;

  const fallback = buildFallbackContext({
    fallbackContext,
    fallbackSnippet,
    filePath,
    lineNumber,
  });
  let resolved;
  if (remoteContext?.available) {
    resolved = remoteContext;
  } else if (isLoading && !remoteContext) {
    resolved = null;
  } else {
    resolved = fallback;
  }
  const displayPath = resolved?.file_path || filePath || "Unknown file";
  const displayLine = lineNumber || resolved?.line_number;
  const lines = resolved?.lines || [];
  const repositoryLink = resolved?.source_url || sourceUrl;

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4 backdrop-blur-sm"
      role="dialog"
      aria-modal="true"
      aria-label={`Code context for ${displayPath}${displayLine ? `:${displayLine}` : ""}`}
      onMouseDown={(event) => {
        if (event.target === event.currentTarget) onClose?.();
      }}
    >
      <div className="flex max-h-[85vh] w-full max-w-4xl flex-col overflow-hidden rounded-panel border border-gray-800 bg-[#0e1011] shadow-2xl">
        <div className="flex items-start justify-between gap-4 border-b border-gray-800/80 px-5 py-4">
          <div className="min-w-0">
            <p className="eyebrow">Code location</p>
            <h2 className="mt-1 flex items-start gap-2 break-all font-mono text-sm text-white">
              <CodeBracketIcon className="mt-0.5 h-4 w-4 flex-shrink-0 text-brass-300" />
              <span>
                {displayPath}
                {displayLine ? `:${displayLine}` : ""}
              </span>
            </h2>
            {resolved?.source === "snippet" && (
              <p className="mt-1 text-xs text-gray-500">
                Showing the captured finding snippet; full file context was not stored for this
                scan.
              </p>
            )}
            {repositoryLink && (
              <a
                href={repositoryLink}
                target="_blank"
                rel="noopener noreferrer"
                className="mt-2 inline-flex items-center gap-1.5 rounded-onyx border border-brass-500/30 bg-brass-500/[0.08] px-3 py-1.5 font-mono text-[10px] uppercase tracking-wider text-brass-300 transition-colors hover:bg-brass-500/15 focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400/40"
              >
                Open source file at line
                <ArrowTopRightOnSquareIcon className="h-3.5 w-3.5" />
              </a>
            )}
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close code viewer"
            className="rounded-onyx p-1.5 text-gray-500 transition-colors hover:bg-white/[0.05] hover:text-white focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400/40"
          >
            <XMarkIcon className="h-5 w-5" />
          </button>
        </div>

        <div className="custom-scrollbar min-h-[160px] overflow-auto bg-[#08090a] p-4">
          {isLoading ? (
            <p className="font-mono text-xs text-gray-500">Loading code context…</p>
          ) : isError && fallback.available ? (
            <CodeLines lines={fallback.lines} highlightLine={displayLine} />
          ) : lines.length > 0 ? (
            <CodeLines lines={lines} highlightLine={displayLine} />
          ) : (
            <p className="font-mono text-xs text-gray-500">
              {resolved?.message || "Source context is unavailable for this finding."}
            </p>
          )}
        </div>
      </div>
    </div>
  );
}

function CodeLines({ lines, highlightLine }) {
  return (
    <pre className="font-mono text-xs leading-6 text-gray-300">
      <code>
        {lines.map((line) => {
          const isMatch = Number(line.number) === Number(highlightLine);
          return (
            <div
              key={line.number}
              className={`flex gap-4 rounded px-1 ${isMatch ? "bg-brass-500/10" : ""}`}
            >
              <span className="w-10 flex-shrink-0 select-none text-right text-gray-600">
                {line.number}
              </span>
              <span className="break-all whitespace-pre-wrap">{line.text}</span>
            </div>
          );
        })}
      </code>
    </pre>
  );
}
