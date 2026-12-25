import { useEffect, useMemo, useState } from "react";
import { Button, EmptyState } from "../ui/StyleComponents";
import { parseUnifiedDiff } from "../../utils/fixDiff";

const LINE_TONES = {
  add: "bg-emerald-500/10 text-emerald-200",
  remove: "bg-red-500/10 text-red-200",
  context: "text-gray-300",
  empty: "bg-[#0b0c0d] text-transparent",
};

const LINE_MARKERS = {
  add: "+",
  remove: "-",
  context: " ",
  empty: "",
};

function buildSplitRows(hunk) {
  const rows = [];
  let removed = [];
  let added = [];

  const flush = () => {
    const count = Math.max(removed.length, added.length);
    for (let index = 0; index < count; index += 1) {
      rows.push({
        old:
          index < removed.length
            ? { kind: "remove", text: removed[index] }
            : { kind: "empty", text: null },
        new:
          index < added.length
            ? { kind: "add", text: added[index] }
            : { kind: "empty", text: null },
      });
    }
    removed = [];
    added = [];
  };

  for (const line of hunk.lines || []) {
    if (line.type === "remove") {
      removed.push(line.text);
    } else if (line.type === "add") {
      added.push(line.text);
    } else {
      flush();
      rows.push({
        old: { kind: "context", text: line.text },
        new: { kind: "context", text: line.text },
      });
    }
  }
  flush();
  return rows;
}

function SplitCell({ cell }) {
  const tone = LINE_TONES[cell.kind] || LINE_TONES.context;
  return (
    <div
      className={`flex min-h-5 gap-2 whitespace-pre border-r border-gray-800/40 px-3 py-0.5 last:border-r-0 ${tone}`}
    >
      <span className="w-2.5 shrink-0 select-none opacity-70" aria-hidden="true">
        {LINE_MARKERS[cell.kind]}
      </span>
      <span className="min-w-0">{cell.text ?? "\u00a0"}</span>
    </div>
  );
}

function UnifiedLine({ line }) {
  const tone = LINE_TONES[line.type] || LINE_TONES.context;
  return (
    <div className={`flex min-h-5 gap-2 whitespace-pre px-3 py-0.5 ${tone}`}>
      <span className="w-2.5 shrink-0 select-none opacity-70" aria-hidden="true">
        {LINE_MARKERS[line.type]}
      </span>
      <span className="min-w-0">{line.text}</span>
    </div>
  );
}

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
  const shownHunks = useMemo(() => {
    if (expanded) return parsed.hunks;
    return parsed.hunks.slice(0, Math.max(0, maxHunks));
  }, [parsed, expanded, maxHunks]);
  const truncated = shownHunks.length < parsed.hunks.length;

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
        className="max-h-[32rem] overflow-auto rounded-onyx border border-gray-800/80 bg-[#0b0c0d] font-mono text-[11px] leading-5 focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400/40 focus-visible:ring-offset-2 focus-visible:ring-offset-[#0b0c0d]"
      >
        <div data-testid="diff-viewer" data-split={String(split)} className="min-w-max">
          {shownHunks.map((hunk, hunkIndex) => (
            <div
              key={`${hunk.header}-${hunkIndex}`}
              className={hunkIndex === 0 ? undefined : "border-t border-gray-800/80"}
            >
              <div className="border-b border-gray-800/60 bg-[#0e1011] px-3 py-1 text-[10px] text-gray-500">
                {hunk.header}
              </div>
              {split ? (
                buildSplitRows(hunk).map((row, rowIndex) => (
                  <div
                    key={rowIndex}
                    className="grid grid-cols-2 border-b border-gray-800/30 last:border-b-0"
                  >
                    <SplitCell cell={row.old} />
                    <SplitCell cell={row.new} />
                  </div>
                ))
              ) : (
                <div>
                  {(hunk.lines || []).map((line, lineIndex) => (
                    <UnifiedLine key={lineIndex} line={line} />
                  ))}
                </div>
              )}
            </div>
          ))}
        </div>
      </div>

      {truncated && (
        <Button variant="outline" size="sm" onClick={() => setExpanded(true)}>
          Show full diff ({parsed.hunks.length - shownHunks.length} more hunks)
        </Button>
      )}
    </div>
  );
}
