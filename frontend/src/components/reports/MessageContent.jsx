import { createContext, useContext, useMemo } from "react";
import ReactMarkdown, { defaultUrlTransform } from "react-markdown";
import remarkGfm from "remark-gfm";
import { CitationChip } from "./CitationChip";

const CITATION_SCHEME = "citation:";

const linkifyCitations = (text, citations) => {
  if (!text) return "";
  const byN = citations && citations.length ? new Map(citations.map((c) => [c.n, c])) : null;
  // Never rewrite bracket numbers inside code fences or inline code.
  return text
    .split(/(```[\s\S]*?```|`[^`\n]*`)/g)
    .map((chunk, index) => {
      if (index % 2 === 1) return chunk;
      return chunk.replace(/\[\[(\d+)\]\]|\[(\d+)\](?!\()/g, (match, pending, settled) => {
        const n = parseInt(pending ?? settled, 10);
        if (settled !== undefined && byN && !byN.has(n)) return match;
        return `[${n}](${CITATION_SCHEME}${n})`;
      });
    })
    .join("");
};

// Stable component identities: re-creating these on every streamed token would
// remount the whole markdown subtree and break selection, scroll, and anchor.
const CitationContext = createContext({ citations: new Map(), onCitationClick: null });

const CodeBlock = ({ node: _node, ...props }) => (
  <pre
    className="my-2 overflow-x-auto rounded-onyx border border-gray-800 bg-black/40 p-3 font-mono text-[12px] leading-relaxed [&_code]:bg-transparent [&_code]:p-0 [&_code]:text-[12px]"
    {...props}
  />
);

const MarkdownLink = ({ node: _node, href, children, ...props }) => {
  const { citations, onCitationClick } = useContext(CitationContext);
  if (href && href.startsWith(CITATION_SCHEME)) {
    const n = parseInt(href.slice(CITATION_SCHEME.length), 10);
    const citation = citations.get(n) ?? null;
    return (
      <CitationChip
        n={n}
        citation={citation}
        pending={!citation}
        onClick={() => onCitationClick?.(n, citation)}
      />
    );
  }
  return (
    <a
      href={href}
      target="_blank"
      rel="noopener noreferrer nofollow"
      className="text-brass-300 underline underline-offset-2 hover:text-brass-200"
      {...props}
    >
      {children}
    </a>
  );
};

const MARKDOWN_COMPONENTS = {
  p: ({ node: _node, ...props }) => (
    <p className="my-2 leading-relaxed first:mt-0 last:mb-0" {...props} />
  ),
  h1: ({ node: _node, ...props }) => (
    <h1 className="mb-2 mt-4 font-display text-lg leading-snug text-white first:mt-0" {...props} />
  ),
  h2: ({ node: _node, ...props }) => (
    <h2
      className="mb-2 mt-4 font-display text-base leading-snug text-white first:mt-0"
      {...props}
    />
  ),
  h3: ({ node: _node, ...props }) => (
    <h3
      className="mb-1.5 mt-3 font-display text-[15px] leading-snug text-brass-200 first:mt-0"
      {...props}
    />
  ),
  h4: ({ node: _node, ...props }) => (
    <h4
      className="mb-1 mt-3 font-mono text-[11px] uppercase tracking-wider text-brass-300 first:mt-0"
      {...props}
    />
  ),
  ul: ({ node: _node, ...props }) => <ul className="my-2 list-disc space-y-1 pl-5" {...props} />,
  ol: ({ node: _node, ...props }) => <ol className="my-2 list-decimal space-y-1 pl-5" {...props} />,
  li: ({ node: _node, ...props }) => <li className="pl-0.5 marker:text-brass-400/70" {...props} />,
  strong: ({ node: _node, ...props }) => <strong className="font-semibold text-white" {...props} />,
  em: ({ node: _node, ...props }) => <em className="italic text-gray-200" {...props} />,
  hr: ({ node: _node, ...props }) => <hr className="my-3 border-gray-800" {...props} />,
  blockquote: ({ node: _node, ...props }) => (
    <blockquote className="my-2 border-l-2 border-brass-500/40 pl-3 text-gray-400" {...props} />
  ),
  pre: CodeBlock,
  code: ({ node: _node, ...props }) => (
    <code
      className="rounded bg-white/[0.06] px-1 py-0.5 font-mono text-[12px] text-brass-100"
      {...props}
    />
  ),
  table: ({ node: _node, ...props }) => (
    <div className="my-2 overflow-x-auto">
      <table className="w-full border-collapse text-left text-xs" {...props} />
    </div>
  ),
  thead: ({ node: _node, ...props }) => (
    <thead className="border-b border-gray-700 text-gray-200" {...props} />
  ),
  th: ({ node: _node, ...props }) => (
    <th className="px-2 py-1 font-mono text-[10px] uppercase tracking-wide" {...props} />
  ),
  td: ({ node: _node, ...props }) => (
    <td className="border-t border-gray-800 px-2 py-1 align-top" {...props} />
  ),
  img: () => null,
  a: MarkdownLink,
};

const urlTransform = (url) => (url.startsWith(CITATION_SCHEME) ? url : defaultUrlTransform(url));

export const MessageContent = ({ text, citations = null, streaming = false, onCitationClick }) => {
  const citationValue = useMemo(
    () => ({
      citations: new Map((citations || []).map((c) => [c.n, c])),
      onCitationClick,
    }),
    [citations, onCitationClick]
  );

  return (
    <div className={`break-words text-sm ${streaming ? "[&>p:last-child]:inline" : ""}`}>
      <CitationContext.Provider value={citationValue}>
        <ReactMarkdown
          remarkPlugins={[remarkGfm]}
          components={MARKDOWN_COMPONENTS}
          urlTransform={urlTransform}
        >
          {linkifyCitations(text, citations)}
        </ReactMarkdown>
      </CitationContext.Provider>
      {streaming && (
        <span
          className="ml-0.5 inline-block h-4 w-2 animate-pulse bg-brass-400 align-middle"
          aria-hidden="true"
        />
      )}
    </div>
  );
};
