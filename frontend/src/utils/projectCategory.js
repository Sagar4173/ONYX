export const BUILT_IN_CATEGORIES = [
  { value: "web_application", label: "Web Application" },
  { value: "mobile_application", label: "Mobile Application" },
  { value: "api_service", label: "API Service" },
  { value: "infrastructure", label: "Infrastructure" },
  { value: "microservice", label: "Microservice" },
  { value: "library", label: "Library/Package" },
  { value: "other", label: "Other" },
];

export const CUSTOM_CATEGORY_SELECT_VALUE = "__custom_category__";

const CATEGORY_LABELS = Object.fromEntries(
  BUILT_IN_CATEGORIES.map((category) => [category.value, category.label])
);

const CUSTOM_CATEGORY_ERROR = "Custom category must be 1-50 characters without control characters.";

export function categoryLabelForValue(category, customCategory) {
  if (category === "other" && typeof customCategory === "string" && customCategory.trim()) {
    return customCategory.trim();
  }
  if (CATEGORY_LABELS[category]) return CATEGORY_LABELS[category];
  if (!category) return "Other";
  const humanized = String(category).replace(/_/g, " ").trim();
  return humanized ? humanized.charAt(0).toUpperCase() + humanized.slice(1) : "Other";
}

export function getCategoryLabel(project) {
  if (!project) return CATEGORY_LABELS.other;
  return categoryLabelForValue(project.category, project.custom_category);
}

function hasControlCharacters(value) {
  for (let index = 0; index < value.length; index += 1) {
    const code = value.charCodeAt(index);
    if (code < 0x20 || code === 0x7f) return true;
  }
  return false;
}

export function validateCustomCategory(rawValue) {
  const raw = typeof rawValue === "string" ? rawValue : "";
  if (hasControlCharacters(raw)) {
    return { value: null, error: CUSTOM_CATEGORY_ERROR };
  }
  const cleaned = raw.trim().replace(/\s+/g, " ");
  if (!cleaned) {
    return { value: null, error: "Enter a custom category (1-50 characters)." };
  }
  if (cleaned.length > 50) {
    return { value: null, error: CUSTOM_CATEGORY_ERROR };
  }
  return { value: cleaned, error: null };
}

export function getCustomCategorySuggestions(projects = []) {
  const seen = new Set();
  const suggestions = [];
  for (const project of Array.isArray(projects) ? projects : []) {
    const candidate = project?.custom_category;
    if (typeof candidate !== "string") continue;
    const { value, error } = validateCustomCategory(candidate);
    if (error || !value) continue;
    const key = value.toLowerCase();
    if (seen.has(key)) continue;
    seen.add(key);
    suggestions.push(value);
  }
  return suggestions.sort((a, b) => a.localeCompare(b));
}
