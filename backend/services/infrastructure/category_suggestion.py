"""Deterministic category suggestions from repository metadata signals."""
import re
from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence, Tuple

_LABELS = {
    "infrastructure": "Infrastructure",
    "microservice": "Microservice",
    "mobile_application": "Mobile Application",
    "library": "Library/Package",
    "api_service": "API Service",
    "web_application": "Web Application",
}

# Ordered first-match rules: (category, languages, topics, description phrases)
_RULES: Sequence[Tuple[str, frozenset, frozenset, Sequence[str]]] = (
    (
        "infrastructure",
        frozenset({"hcl", "terraform"}),
        frozenset({
            "terraform",
            "kubernetes",
            "k8s",
            "helm",
            "pulumi",
            "ansible",
            "cloudformation",
            "infrastructure-as-code",
            "infrastructure as code",
            "iac",
            "hcl",
        }),
        (
            "terraform",
            "kubernetes",
            "k8s",
            "helm",
            "pulumi",
            "ansible",
            "cloudformation",
            "infrastructure as code",
            "infrastructure-as-code",
            "iac",
            "hcl",
        ),
    ),
    (
        "microservice",
        frozenset(),
        frozenset({
            "microservice",
            "microservices",
            "service-mesh",
            "service mesh",
            "istio",
        }),
        ("microservice", "microservices", "service mesh", "service-mesh", "istio"),
    ),
    (
        "mobile_application",
        frozenset({"swift", "kotlin", "dart", "objective-c", "objective c"}),
        frozenset({
            "android",
            "ios",
            "flutter",
            "react-native",
            "react native",
            "mobile",
        }),
        (
            "android",
            "ios",
            "flutter",
            "react native",
            "react-native",
            "mobile app",
            "mobile application",
            "mobile",
        ),
    ),
    (
        "library",
        frozenset(),
        frozenset({"sdk", "library", "package", "npm", "pypi", "crate", "nuget"}),
        (
            "library",
            "package",
            "sdk",
            "npm package",
            "pypi package",
            "nuget package",
            "crate",
        ),
    ),
    (
        "api_service",
        frozenset(),
        frozenset({
            "api",
            "rest",
            "graphql",
            "backend",
            "backend-service",
            "backend service",
            "fastapi",
            "django",
            "flask",
            "express",
            "spring-boot",
            "spring boot",
        }),
        (
            "rest api",
            "api service",
            "api",
            "rest",
            "graphql",
            "backend service",
            "fastapi",
            "django",
            "flask",
            "express",
            "spring boot",
        ),
    ),
    (
        "web_application",
        frozenset({"html", "css"}),
        frozenset({
            "react",
            "vue",
            "angular",
            "svelte",
            "next.js",
            "nextjs",
            "frontend",
            "front-end",
            "full-stack",
            "fullstack",
            "website",
            "web-app",
            "webapp",
            "web app",
        }),
        (
            "react",
            "vue",
            "angular",
            "svelte",
            "next.js",
            "nextjs",
            "frontend",
            "front-end",
            "full-stack",
            "fullstack",
            "website",
            "web application",
            "web app",
        ),
    ),
)

_NAME_CUES: Sequence[Tuple[str, str]] = (
    ("-api", "api_service"),
    ("-webapp", "web_application"),
    ("-mobile", "mobile_application"),
    ("-infra", "infrastructure"),
    ("-sdk", "library"),
    ("-lib", "library"),
    ("-service", "microservice"),
)


@dataclass(frozen=True)
class CategorySuggestion:
    category: str
    custom_category: Optional[str]
    label: str
    reason: str

    def to_dict(self) -> Dict[str, Optional[str]]:
        return {
            "category": self.category,
            "custom_category": self.custom_category,
            "label": self.label,
            "reason": self.reason,
        }


def _has_phrase(text: str, phrase: str) -> bool:
    pattern = r"(?<![a-z0-9])" + re.escape(phrase) + r"(?![a-z0-9])"
    return re.search(pattern, text) is not None


def _format_reason(signals: List[str]) -> str:
    if len(signals) == 1:
        return f"Suggested from {signals[0]}"
    if len(signals) == 2:
        return f"Suggested from {signals[0]} and {signals[1]}"
    return "Suggested from " + ", ".join(signals[:-1]) + f", and {signals[-1]}"


def _unique(items: List[str]) -> List[str]:
    seen = set()
    result = []
    for item in items:
        if item not in seen:
            seen.add(item)
            result.append(item)
    return result


def suggest_category(
    *,
    name: str = "",
    description: Optional[str] = None,
    language: Optional[str] = None,
    topics: Optional[List[str]] = None,
) -> Optional[CategorySuggestion]:
    language_display = (language or "").strip()
    language_key = language_display.lower()
    topic_list = _unique(
        [str(topic).strip().lower() for topic in (topics or []) if str(topic).strip()]
    )
    description_lower = (description or "").lower()

    for category, languages, rule_topics, phrases in _RULES:
        signals: List[str] = []
        if language_key and language_key in languages:
            signals.append(f"language {language_display}")
        for topic in topic_list:
            if topic in rule_topics:
                signals.append(f"topic {topic}")
        for phrase in phrases:
            if _has_phrase(description_lower, phrase):
                signals.append(f"repository description mentions {phrase}")
        if signals:
            signals = _unique(signals)
            return CategorySuggestion(
                category=category,
                custom_category=None,
                label=_LABELS[category],
                reason=_format_reason(signals),
            )

    normalized_name = (name or "").strip().lower()
    if normalized_name.endswith(".git"):
        normalized_name = normalized_name[:-4]
    for suffix, category in _NAME_CUES:
        if normalized_name.endswith(suffix):
            return CategorySuggestion(
                category=category,
                custom_category=None,
                label=_LABELS[category],
                reason=_format_reason([f"repository name suffix {suffix}"]),
            )
    return None
