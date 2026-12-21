"""Entry point for the two executables in the Windows bundle."""

import sys
from pathlib import Path

if __name__ == "__main__":
    if Path(sys.executable).stem.lower() == "bandit":
        from bandit.cli.main import main
    else:
        from onyx_cli import main

    sys.exit(main())
