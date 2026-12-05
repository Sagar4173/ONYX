"""Track which environment variables were supplied by the process.

``app.py`` calls ``load_dotenv()`` before importing the routers. python-dotenv
copies values from ``backend/.env`` into ``os.environ``, so checking
``os.environ`` at request time cannot distinguish a deployment-injected
variable from one that was merely loaded from the dotenv file.

``snapshot()`` must be called before ``load_dotenv()``. The admin webhook
rotation endpoint uses ``is_process_managed()`` to refuse a rotation that the
process environment would shadow.
"""
import os
from typing import FrozenSet

_process_environment: FrozenSet[str] = frozenset()


def snapshot() -> None:
    """Record the environment variables present before dotenv loading."""
    global _process_environment
    _process_environment = frozenset(os.environ)


def is_process_managed(name: str) -> bool:
    """Return True when ``name`` was present before dotenv loading."""
    return name in _process_environment
