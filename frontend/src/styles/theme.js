/**
 * ONYX design tokens — Obsidian & Brass.
 *
 * CSS/Tailwind are the primary styling surface. These JS tokens exist for
 * canvas, chart, and inline-style consumers. Values are intentionally solid,
 * not gradients: the brand restraint is the point.
 */

export const colors = {
  primary: {
    50: "#fbf7ec",
    100: "#f5ebcd",
    200: "#ecd9a0",
    300: "#e0c06d",
    400: "#d3a747",
    500: "#c08d33",
    600: "#a37128",
    700: "#825524",
    800: "#654021",
    900: "#4a2f1b",
    950: "#2a1a0e",
  },

  accent: {
    50: "#f8f4ef",
    100: "#efe6da",
    200: "#ddcab5",
    300: "#c7a98b",
    400: "#ac8562",
    500: "#916a49",
    600: "#76533a",
    700: "#5c3f2e",
    800: "#443026",
    900: "#2e211b",
    950: "#1a120f",
  },

  background: {
    primary: "#0b0c0d",
    secondary: "#111314",
    tertiary: "#17191a",
    accent: "#17191a",
    card: "#111314",
    cardHover: "#17191a",
  },

  text: {
    primary: "#f4f1ea",
    secondary: "#a8a59c",
    muted: "#74716a",
    accent: "#d3a747",
  },

  success: {
    light: "#b9e1c5",
    main: "#5daf78",
    dark: "#2f764c",
    bg: "rgba(93, 175, 120, 0.1)",
  },
  warning: {
    light: "#f5ebcd",
    main: "#d3a747",
    dark: "#a37128",
    bg: "rgba(211, 167, 71, 0.1)",
  },
  danger: {
    light: "#f1c3bf",
    main: "#d06f66",
    dark: "#9c3c34",
    bg: "rgba(208, 111, 102, 0.1)",
  },
  info: {
    light: "#c6dbe4",
    main: "#719fb4",
    dark: "#446a7e",
    bg: "rgba(113, 159, 180, 0.1)",
  },

  severity: {
    critical: { bg: "#2a1513", text: "#e39b94", border: "#9c3c34" },
    high: { bg: "#2b1e12", text: "#d98a52", border: "#a35a2a" },
    medium: { bg: "#2a2311", text: "#e0c06d", border: "#a37128" },
    low: { bg: "#17262c", text: "#9dc0d0", border: "#446a7e" },
    info: { bg: "#1c1d1e", text: "#a8a59c", border: "#3b3a36" },
  },

  border: {
    primary: "#212224",
    secondary: "#3b3a36",
    light: "#5c5952",
  },
};

export const gradients = {
  // Solid replacements. Kept under the same names for legacy consumers.
  primary: "#d3a747",
  secondary: "#c08d33",
  success: "#5daf78",
  warning: "#d3a747",
  danger: "#d06f66",
  dark: "#0b0c0d",
  glow: "#0b0c0d",
};

export const spacing = {
  xs: "0.25rem",
  sm: "0.5rem",
  md: "1rem",
  lg: "1.5rem",
  xl: "2rem",
  "2xl": "3rem",
  "3xl": "4rem",
};

export const typography = {
  fontFamily: {
    sans: '"Instrument Sans Variable", "Instrument Sans", ui-sans-serif, system-ui, sans-serif',
    display: '"Instrument Serif", "Iowan Old Style", Georgia, serif',
    mono: '"JetBrains Mono Variable", "JetBrains Mono", ui-monospace, monospace',
  },
  fontSize: {
    xs: "0.75rem",
    sm: "0.875rem",
    base: "1rem",
    lg: "1.125rem",
    xl: "1.25rem",
    "2xl": "1.5rem",
    "3xl": "1.875rem",
    "4xl": "2.25rem",
  },
  fontWeight: {
    normal: 400,
    medium: 500,
    semibold: 600,
    bold: 700,
  },
};

export const shadows = {
  sm: "0 1px 2px 0 rgba(0, 0, 0, 0.4)",
  md: "0 4px 10px -4px rgba(0, 0, 0, 0.6)",
  lg: "0 16px 32px -24px rgba(0, 0, 0, 0.8)",
  xl: "0 24px 48px -32px rgba(0, 0, 0, 0.9)",
  glow: "0 0 0 1px rgba(211, 167, 71, 0.18)",
  glowSuccess: "0 0 0 1px rgba(93, 175, 120, 0.18)",
  glowDanger: "0 0 0 1px rgba(208, 111, 102, 0.18)",
};

export const borderRadius = {
  none: "0",
  sm: "0.25rem",
  md: "0.375rem",
  lg: "0.5rem",
  xl: "0.625rem",
  "2xl": "0.875rem",
  panel: "0.875rem",
  full: "9999px",
};

export const transitions = {
  fast: "all 0.15s ease",
  normal: "all 0.2s ease",
  slow: "all 0.3s ease",
  colors: "color 0.2s ease, background-color 0.2s ease, border-color 0.2s ease",
};

export const zIndex = {
  dropdown: 1000,
  sticky: 1020,
  fixed: 1030,
  modalBackdrop: 1040,
  modal: 1050,
  popover: 1060,
  tooltip: 1070,
  toast: 1080,
};

export const animations = {
  staggerDelay: (index, baseDelay = 0.1) => ({
    animationDelay: `${index * baseDelay}s`,
  }),
  duration: (seconds) => ({
    animationDuration: `${seconds}s`,
  }),
  timing: (delay, duration) => ({
    animationDelay: `${delay}s`,
    animationDuration: `${duration}s`,
  }),
};

export const dynamicStyles = {
  progressWidth: (percentage) => ({
    width: `${Math.min(Math.max(percentage, 0), 100)}%`,
  }),
  size: (width, height = width) => ({
    width: typeof width === "number" ? `${width}px` : width,
    height: typeof height === "number" ? `${height}px` : height,
  }),
  chartDimensions: (width, height) => ({ width, height }),
  barHeight: (value, maxValue, maxHeight = 100) => ({
    height: `${(value / maxValue) * maxHeight}%`,
  }),
  glow: () => ({}),
  boxGlow: () => ({}),
};

export const severityColors = {
  critical: {
    bg: "#2a1513",
    text: "#e39b94",
    border: "#9c3c34",
    gradient: "from-red-900 to-red-800",
    tailwind: "bg-red-900/70 text-red-200 border-red-700",
  },
  high: {
    bg: "#2b1e12",
    text: "#d98a52",
    border: "#a35a2a",
    gradient: "from-orange-900 to-orange-800",
    tailwind: "bg-orange-900/70 text-orange-200 border-orange-700",
  },
  medium: {
    bg: "#2a2311",
    text: "#e0c06d",
    border: "#a37128",
    gradient: "from-yellow-900 to-yellow-800",
    tailwind: "bg-yellow-900/70 text-yellow-200 border-yellow-700",
  },
  low: {
    bg: "#17262c",
    text: "#9dc0d0",
    border: "#446a7e",
    gradient: "from-blue-900 to-blue-800",
    tailwind: "bg-cyan-900/70 text-cyan-200 border-cyan-700",
  },
  info: {
    bg: "#1c1d1e",
    text: "#a8a59c",
    border: "#3b3a36",
    gradient: "from-gray-800 to-gray-700",
    tailwind: "bg-gray-700 text-gray-300 border-gray-600",
  },
};

export const getSeverityStyles = (severity) => {
  return severityColors[severity?.toLowerCase()] || severityColors.info;
};

export default {
  colors,
  gradients,
  spacing,
  typography,
  shadows,
  borderRadius,
  transitions,
  zIndex,
  animations,
  dynamicStyles,
  severityColors,
  getSeverityStyles,
};
