import { useEffect, useRef, useState } from "react";
import { motion, AnimatePresence } from "framer-motion";
import {
  ChatBubbleLeftRightIcon,
  CodeBracketIcon,
  ExclamationTriangleIcon,
  LightBulbIcon,
  PaperAirplaneIcon,
  ShieldCheckIcon,
  SparklesIcon,
  XMarkIcon,
} from "@heroicons/react/24/outline";
import { Button, Input, Spinner } from "../ui/StyleComponents";
import { AIStateBlock } from "../common/AIStateBlock";
import { QuotaNotice } from "../common/QuotaNotice";
import { MessageContent } from "./MessageContent";
import { CitationPanel } from "./CitationPanel";
import { useConversation } from "../../hooks/useConversation";
import { useSSEStream } from "../../hooks/useSSEStream";

const SUGGESTED_QUESTIONS = [
  "What are the most critical vulnerabilities in this scan?",
  "How can I fix the SQL injection vulnerabilities found?",
  "What's the overall security posture of this project?",
  "Which compliance frameworks are impacted?",
  "Show me the riskiest finding and how to remediate it.",
];

const getIconForText = (text) => {
  const lower = text.toLowerCase();
  if (lower.includes("critical") || lower.includes("risk"))
    return <ExclamationTriangleIcon className="h-4 w-4 text-red-300" />;
  if (lower.includes("fix") || lower.includes("remediat") || lower.includes("secure"))
    return <ShieldCheckIcon className="h-4 w-4 text-green-400" />;
  if (lower.includes("code") || lower.includes("sql") || lower.includes("xss"))
    return <CodeBracketIcon className="h-4 w-4 text-brass-300" />;
  if (lower.includes("compliance") || lower.includes("framework"))
    return <LightBulbIcon className="h-4 w-4 text-amber-300" />;
  return <SparklesIcon className="h-4 w-4 text-bronze-300" />;
};

export const AIChatPanel = ({ scanId }) => {
  const [input, setInput] = useState("");
  const [streamError, setStreamError] = useState(null);
  const [quota, setQuota] = useState(null); // { retryAfter: number|null } | null (null = inactive)
  const [citation, setCitation] = useState(null); // {n, citation} | null
  const listRef = useRef(null);
  const {
    messages,
    pushUser,
    beginAssistant,
    appendDelta,
    finishAssistant,
    settleAssistant,
    failAssistant,
    removeMessage,
    getMessage,
  } = useConversation(scanId);
  const { status, send, abort } = useSSEStream();

  const active = status === "connecting" || status === "streaming";

  useEffect(() => {
    const el = listRef.current;
    if (!el) return;
    if (typeof el.scrollTo === "function") {
      el.scrollTo({ top: el.scrollHeight, behavior: "smooth" });
    } else {
      el.scrollTop = el.scrollHeight;
    }
  }, [messages, status]);

  const runStream = async (userMessage, baseMessages) => {
    const prior = baseMessages || messages;
    const history = [...prior, { role: "user", content: userMessage }]
      .slice(-20)
      .map((m) => ({ role: m.role, content: m.content }));
    const id = beginAssistant();
    const outcome = await send({
      scanId,
      message: userMessage,
      history,
      onEvent: (event) => {
        if (event.type === "delta") appendDelta(id, event.text);
        if (event.type === "done") finishAssistant(id, event);
      },
    });

    if (outcome.status === "done") {
      settleAssistant(id); // no-op when finishAssistant already ran
      return;
    }
    if (outcome.status === "aborted") {
      settleAssistant(id);
      return;
    }
    const detail = outcome.error?.message || "AI chat service unavailable";
    const partial = getMessage(id)?.text;
    if (outcome.status === "rate_limited") {
      setQuota({ retryAfter: outcome.error?.retryAfter ?? null });
      if (partial) settleAssistant(id);
      else failAssistant(id, detail);
      return;
    }
    if (partial) {
      settleAssistant(id);
      setStreamError(detail);
    } else {
      failAssistant(id, detail);
      setStreamError(null);
    }
  };

  const sendMessage = async (text, baseMessages) => {
    const userMessage = text || input;
    if (!userMessage.trim() || active) return;
    setStreamError(null);
    setQuota(null);
    setInput("");
    pushUser(userMessage);
    await runStream(userMessage, baseMessages);
  };

  const retryLast = () => {
    if (active) return;
    const list = [...messages];
    const staleIds = [];
    while (list.length > 0 && list[list.length - 1].role === "assistant") {
      staleIds.push(list.pop().id);
    }
    const lastUser = list.pop();
    if (!lastUser || lastUser.role !== "user") return;
    staleIds.push(lastUser.id);
    staleIds.forEach((id) => removeMessage(id));
    sendMessage(lastUser.content, list);
  };

  const lastCompleted = [...messages]
    .reverse()
    .find((m) => m.role === "assistant" && !m.streaming && !m.isError);

  return (
    <motion.div
      initial={{ opacity: 0, y: 10 }}
      animate={{ opacity: 1, y: 0 }}
      className="overflow-hidden rounded-panel border border-gray-800/80 bg-[#0e1011]"
    >
      <div className="flex items-center justify-between border-b border-gray-800/80 px-6 py-4">
        <div className="flex items-center gap-3">
          <div className="flex h-9 w-9 items-center justify-center rounded-onyx border border-brass-500/25 bg-brass-500/[0.06]">
            <ChatBubbleLeftRightIcon className="h-5 w-5 text-brass-300" />
          </div>
          <div>
            <h3 className="font-display text-xl leading-tight text-white">AI Security Chat</h3>
            <p className="text-xs text-gray-500">Ask questions about your scan results</p>
          </div>
        </div>
        {active && (
          <span className="flex items-center gap-2 font-mono text-[10px] uppercase tracking-eyebrow text-brass-300">
            <Spinner size="sm" />
            {status === "streaming" ? "Responding" : "Connecting"}
          </span>
        )}
      </div>

      <div ref={listRef} className="h-80 space-y-4 overflow-y-auto p-4">
        {messages.length === 0 && !active && (
          <div className="flex h-full flex-col items-center justify-center text-center">
            <ChatBubbleLeftRightIcon className="mb-3 h-12 w-12 text-gray-600" />
            <p className="mb-4 max-w-md text-sm text-gray-400">
              Ask anything about this security scan — vulnerabilities, fixes, compliance, or risks.
            </p>
            <div className="w-full max-w-md space-y-2">
              {SUGGESTED_QUESTIONS.map((q, i) => (
                <button
                  key={i}
                  type="button"
                  onClick={() => sendMessage(q)}
                  className="flex w-full items-center gap-2 rounded-onyx border border-gray-800 bg-[#0b0c0d] px-4 py-2.5 text-left text-sm text-gray-300 transition-colors hover:border-gray-700 hover:text-white focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400/40 focus-visible:ring-offset-2 focus-visible:ring-offset-[#0b0c0d]"
                >
                  {getIconForText(q)}
                  {q}
                </button>
              ))}
            </div>
          </div>
        )}

        <AnimatePresence>
          {messages.map((msg) =>
            msg.role === "user" ? (
              <motion.div
                key={msg.id}
                initial={{ opacity: 0, y: 10 }}
                animate={{ opacity: 1, y: 0 }}
                className="flex justify-end"
              >
                <div className="max-w-[85%] rounded-onyx border border-brass-500/25 bg-brass-500/[0.09] px-4 py-3 text-brass-100">
                  <p className="whitespace-pre-wrap break-words text-sm">{msg.content}</p>
                </div>
              </motion.div>
            ) : (
              <motion.div
                key={msg.id}
                initial={{ opacity: 0, y: 10 }}
                animate={{ opacity: 1, y: 0 }}
                className="flex justify-start"
              >
                {msg.isError ? (
                  <AIStateBlock
                    variant="error"
                    title="The assistant could not respond"
                    description={msg.content}
                    className="w-full max-w-[85%]"
                  />
                ) : (
                  <div className="max-w-[85%] rounded-onyx border border-gray-800 bg-[#0b0c0d] px-4 py-3 text-gray-300">
                    {msg.model && (
                      <div className="mb-1 flex items-center gap-1">
                        <SparklesIcon className="h-3 w-3 text-brass-400" />
                        <span className="font-mono text-[9px] uppercase tracking-wider text-brass-300">
                          {msg.model}
                        </span>
                      </div>
                    )}
                    <MessageContent
                      text={msg.streaming ? msg.text : (msg.content ?? msg.text)}
                      streaming={msg.streaming}
                      citations={msg.citations}
                      onCitationClick={(n, cite) => setCitation({ n, citation: cite })}
                    />
                    {msg.partial && !msg.streaming && !msg.isError && (
                      <p className="mt-1 font-mono text-[10px] text-amber-300/80">
                        Partial response — connection ended early.
                      </p>
                    )}
                  </div>
                )}
              </motion.div>
            )
          )}
        </AnimatePresence>

        {status === "connecting" && (
          <div className="flex justify-start">
            <AIStateBlock
              variant="loading"
              title="Analyzing scan data..."
              className="w-full max-w-md"
            />
          </div>
        )}

        {quota && !active && <QuotaNotice retryAfter={quota.retryAfter} onRetry={retryLast} />}

        {streamError && !quota && !active && (
          <AIStateBlock
            variant="error"
            title="Response interrupted"
            description={streamError}
            onRetry={retryLast}
          />
        )}

        <div className="sr-only" aria-live="polite">
          {lastCompleted?.content ? `Answer: ${lastCompleted.content}` : ""}
        </div>
      </div>

      <div className="border-t border-gray-800/80 p-4">
        <div className="flex items-center gap-2">
          <Input
            type="text"
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey) {
                e.preventDefault();
                sendMessage();
              }
            }}
            placeholder="Ask about vulnerabilities, fixes, compliance..."
            disabled={active}
            aria-label="Chat message"
          />
          {active ? (
            <Button
              variant="danger"
              size="md"
              onClick={abort}
              leftIcon={<XMarkIcon className="h-5 w-5" />}
              aria-label="Stop response"
            >
              Stop
            </Button>
          ) : (
            <Button
              variant="primary"
              size="md"
              onClick={() => sendMessage()}
              disabled={!input.trim()}
              aria-label="Send message"
              leftIcon={<PaperAirplaneIcon className="h-5 w-5" />}
            />
          )}
        </div>
      </div>

      <CitationPanel
        isOpen={citation != null}
        onClose={() => setCitation(null)}
        n={citation?.n ?? 1}
        citation={citation?.citation ?? null}
      />
    </motion.div>
  );
};
