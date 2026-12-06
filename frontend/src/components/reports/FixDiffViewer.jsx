import { useEffect, useMemo, useState } from "react";
import ReactDiffViewer from "react-diff-viewer-continued";
import { Button, EmptyState } from "../ui/StyleComponents";
import { buildViewerTexts, parseUnifiedDiff } from "../../utils/fixDiff";

const DARK_STYLES = {
  variables: {
    dark: {
      diffViewerBackground: "#0b0c0d",
      diffViewerColor: "#e8e4d9",
      addedBackground: "rgba(93, 175, 120, 0.1)",
      addedColor: "#b8d9c2",
      removedBackground: "rgba(208, 111, 102, 0.12)",
      removedColor: "#e8b8b3",
      wordAddedBackground: "rgba(93, 175, 120, 0.24)",
      wordRemovedBackground: "rgba(208, 111, 102, 0.24)",
      addedGutterBackground: "rgba(93, 175, 120, 0.14)",
      removedGutterBackground: "rgba(208, 111, 102, 0.16)",
      gutterBackground: "#0e1011",
      gutterBackgroundDark: "#0b0c0d",
      gutterColor: "#6b6f70",
      codeFoldBackground: "#0e1011",
      codeFoldGutterBackground: "#0b0c0d",
      codeFoldContentColor: "#8b877c",
      emptyLineBackground: "#0b0c0d",
      diffViewerTitleBackground: "#0e1011",
      diffViewerTitleColor: "#a8a49a",
      diffViewerTitleBorderColor: "#232728",
    },
  },
};

export function FixDiffViewer({ diff, maxHunks = 12 }) {
  const [split, setSplit] = useState(true);
  const [expanded, setExpanded] = useState(false);

  useEffect(() => {
    if (typeof window.matchMedia !== "function") return undefined;
    const mql = window.matchMedia("(max-width: 767px)");
    const sync = () => setSplit(!mql.matches);
    sync();
    mql.addEventListener?.("change", sync);
    return () => mql.removeEventListener?.("change", sync);
  }, []);

  const parsed = useMemo(() => parseUnifiedDiff(diff), [diff]);
  const view = useMemo(
    () => buildViewerTexts(parsed, { maxHunks: expanded ? Infinity : maxHunks }),
    [parsed, expanded, maxHunks]
  );

  if (!parsed.hunks.length) {
    return <EmptyState title="No changes" description="The fix agent proposed no code changes." />;
  }

  return (
    <div className="space-y-3">
      <div className="flex items-center justify-between gap-2">
        <p className="text-xs text-gray-500">
          {parsed.hunks.length} hunk{parsed.hunks.length === 1 ? "" : "s"} · +{parsed.addedLines} −
          {parsed.removedLines}
        </p>
        <div className="flex gap-1" role="group" aria-label="Diff layout">
          <Button
            size="sm"
            variant={split ? "primary" : "outline"}
            aria-pressed={split}
            onClick={() => setSplit(true)}
          >
            Split
          </Button>
          <Button
            size="sm"
            variant={!split ? "primary" : "outline"}
            aria-pressed={!split}
            onClick={() => setSplit(false)}
          >
            Unified
          </Button>
        </div>
      </div>

      <div
        role="region"
        aria-label="Proposed fix diff"
        tabIndex={0}
        className="max-h-[32rem] overflow-auto rounded-onyx border border-gray-800/80 bg-[#0b0c0d] focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400/40 focus-visible:ring-offset-2 focus-visible:ring-offset-[#0b0c0d]"
      >
        <ReactDiffViewer
          oldValue={view.oldText}
          newValue={view.newText}
          splitView={split}
          useDarkTheme
          hideLineNumbers
          styles={DARK_STYLES}
        />
      </div>

      {view.truncated && (
        <Button variant="outline" size="sm" onClick={() => setExpanded(true)}>
          Show full diff ({view.totalHunks - view.shownHunks} more hunks)
        </Button>
      )}
    </div>
  );
}
