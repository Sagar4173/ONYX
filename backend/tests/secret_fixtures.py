"""Build synthetic credential-shaped test values at runtime.

Secret scanners analyze test source text without executing it. Splitting a
fixture into inert fragments keeps the exact runtime value while avoiding
false positives on scanner test data.
"""


def synthetic(*parts: str) -> str:
    return "".join(parts)
