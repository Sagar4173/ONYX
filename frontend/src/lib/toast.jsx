import { useSyncExternalStore } from "react";

/**
 * Small, dependency-free toast store for ONYX.
 *
 * The previous react-hot-toast dependency injected runtime <style> tags via
 * goober. ONYX now serves a strict CSP without unsafe-inline style elements,
 * so notifications are rendered with React and static / inline-attribute
 * styling only.
 */

const DEFAULT_DURATION = 4000;
const TYPE_DURATIONS = {
  success: 3000,
  error: 5000,
  loading: Infinity,
  blank: DEFAULT_DURATION,
};

let toasts = [];
let nextId = 1;
const listeners = new Set();
const timers = new Map();

function emit() {
  for (const listener of listeners) listener();
}

function subscribe(listener) {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

function getSnapshot() {
  return toasts;
}

function clearTimer(id) {
  const timer = timers.get(id);
  if (timer !== undefined) {
    clearTimeout(timer);
    timers.delete(id);
  }
}

function removeToast(id) {
  clearTimer(id);
  const next = toasts.filter((item) => item.id !== id);
  if (next.length === toasts.length) return;
  toasts = next;
  emit();
}

function dismiss(id) {
  if (id === undefined) {
    for (const item of toasts) clearTimer(item.id);
    if (toasts.length > 0) {
      toasts = [];
      emit();
    }
    return;
  }
  removeToast(id);
}

function upsert(message, options = {}, type = "blank") {
  const requestedId = options.id;
  const id = requestedId ?? nextId++;
  if (requestedId !== undefined && typeof requestedId === "number") {
    nextId = Math.max(nextId, requestedId + 1);
  }

  const duration =
    options.duration !== undefined ? options.duration : (TYPE_DURATIONS[type] ?? DEFAULT_DURATION);
  const item = {
    id,
    message,
    type,
    icon: options.icon,
    style: options.style,
    className: options.className,
    duration,
  };

  clearTimer(id);
  const existingIndex = toasts.findIndex((entry) => entry.id === id);
  if (existingIndex >= 0) {
    toasts = toasts.map((entry, index) => (index === existingIndex ? item : entry));
  } else {
    toasts = [...toasts, item];
  }

  if (Number.isFinite(duration) && duration > 0) {
    timers.set(
      id,
      setTimeout(() => {
        timers.delete(id);
        removeToast(id);
      }, duration)
    );
  }

  emit();
  return id;
}

function toast(message, options) {
  return upsert(message, options, "blank");
}

toast.success = (message, options) => upsert(message, options, "success");
toast.error = (message, options) => upsert(message, options, "error");
toast.loading = (message, options) => upsert(message, options, "loading");
toast.dismiss = dismiss;

export { toast };

function statusIcon(type) {
  if (type === "success") {
    return (
      <svg viewBox="0 0 20 20" className="h-4 w-4" aria-hidden="true">
        <circle cx="10" cy="10" r="8" fill="none" stroke="currentColor" strokeWidth="1.5" />
        <path
          d="M6.5 10.2l2.3 2.3 4.7-4.9"
          fill="none"
          stroke="currentColor"
          strokeWidth="1.8"
          strokeLinecap="round"
          strokeLinejoin="round"
        />
      </svg>
    );
  }
  if (type === "error") {
    return (
      <svg viewBox="0 0 20 20" className="h-4 w-4" aria-hidden="true">
        <circle cx="10" cy="10" r="8" fill="none" stroke="currentColor" strokeWidth="1.5" />
        <path
          d="M10 5.8v5.1M10 13.8h.01"
          fill="none"
          stroke="currentColor"
          strokeWidth="1.8"
          strokeLinecap="round"
        />
      </svg>
    );
  }
  if (type === "loading") {
    return (
      <svg viewBox="0 0 20 20" className="h-4 w-4 animate-spin" aria-hidden="true">
        <circle
          cx="10"
          cy="10"
          r="7"
          fill="none"
          stroke="currentColor"
          strokeOpacity="0.25"
          strokeWidth="2"
        />
        <path
          d="M17 10a7 7 0 0 0-7-7"
          fill="none"
          stroke="currentColor"
          strokeWidth="2"
          strokeLinecap="round"
        />
      </svg>
    );
  }
  return null;
}

const ICON_COLORS = {
  success: "#5daf78",
  error: "#d06f66",
  loading: "#d3a747",
  blank: "#f4f1ea",
};

const POSITION_STYLES = {
  "top-left": { top: 16, left: 16, alignItems: "flex-start" },
  "top-center": { top: 16, left: "50%", transform: "translateX(-50%)", alignItems: "center" },
  "top-right": { top: 16, right: 16, alignItems: "flex-end" },
  "bottom-left": { bottom: 16, left: 16, alignItems: "flex-start" },
  "bottom-center": {
    bottom: 16,
    left: "50%",
    transform: "translateX(-50%)",
    alignItems: "center",
  },
  "bottom-right": { bottom: 16, right: 16, alignItems: "flex-end" },
};

const BASE_TOAST_STYLE = {
  display: "flex",
  alignItems: "flex-start",
  gap: 10,
  padding: "10px 14px",
  borderRadius: 10,
  background: "#111314",
  color: "#f4f1ea",
  border: "1px solid rgba(244, 241, 234, 0.1)",
  boxShadow: "0 24px 48px -24px rgba(0, 0, 0, 0.9)",
  fontSize: 13,
  lineHeight: 1.45,
  maxWidth: 480,
  pointerEvents: "auto",
};

function ToastItem({ item, baseStyle }) {
  const content = typeof item.message === "function" ? item.message({ id: item.id }) : item.message;
  const icon =
    item.icon !== undefined ? (
      <span aria-hidden="true" className="shrink-0 leading-5">
        {item.icon}
      </span>
    ) : (
      statusIcon(item.type)
    );

  return (
    <div
      role={item.type === "error" ? "alert" : "status"}
      aria-live={item.type === "error" ? "assertive" : "polite"}
      className={`onyx-toast ${item.className || ""}`.trim()}
      style={{
        ...BASE_TOAST_STYLE,
        ...baseStyle,
        ...item.style,
      }}
    >
      {icon && (
        <span
          className="shrink-0 pt-0.5"
          style={{ color: ICON_COLORS[item.type] || ICON_COLORS.blank }}
        >
          {icon}
        </span>
      )}
      <div className="min-w-0 flex-1 break-words">{content}</div>
    </div>
  );
}

export function Toaster({
  position = "top-right",
  gutter = 8,
  reverseOrder = false,
  containerStyle,
  toastOptions = {},
}) {
  const items = useSyncExternalStore(subscribe, getSnapshot, getSnapshot);
  if (items.length === 0) return null;

  const visible = reverseOrder ? [...items].reverse() : items;
  const positionStyle = POSITION_STYLES[position] || POSITION_STYLES["top-right"];
  const baseStyle = {
    ...BASE_TOAST_STYLE,
    ...(toastOptions.style || {}),
  };

  return (
    <div
      id="_rht_toaster"
      aria-live="polite"
      style={{
        position: "fixed",
        zIndex: 9999,
        display: "flex",
        flexDirection: "column",
        gap: gutter,
        pointerEvents: "none",
        ...positionStyle,
        ...containerStyle,
      }}
    >
      {visible.map((item) => (
        <ToastItem key={item.id} item={item} baseStyle={baseStyle} />
      ))}
    </div>
  );
}

export default toast;
