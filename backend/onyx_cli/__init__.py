"""ONYX command-line tools and standalone local scanner."""
__version__ = "1.3.1"


def main(argv=None) -> int:
    """Run the ONYX command-line interface."""
    from .cli import main as run

    return run(argv)


__all__ = ["__version__", "main"]
