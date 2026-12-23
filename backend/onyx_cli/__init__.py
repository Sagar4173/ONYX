"""ONYX command-line tools and standalone local scanner."""
__version__ = "1.1.0"


def main(argv=None) -> int:
    """Run the ONYX command-line interface."""
    from .cli import main as run

    return run(argv)


__all__ = ["__version__", "main"]
