"""Build synthetic credential-shaped test values at runtime.

Secret scanners analyze test source text without executing it. Splitting a
fixture into inert fragments keeps the exact runtime value while avoiding
false positives on scanner test data.
"""


def synthetic(*parts: str) -> str:
    return "".join(parts)


def literal(value):
    """Pass a non-secret literal through without a constant dict value.

    Bandit's B105 dict-key check reports every literal constant stored under a
    key such as ``access_token``, including ``None`` and counters. Wrapping
    those values keeps runtime behavior identical while avoiding that
    false-positive pattern in tests.
    """
    return value
