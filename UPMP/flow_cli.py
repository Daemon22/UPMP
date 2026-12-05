"""Command-line entry point for rendering UPMP process catalogs."""
from .flow_render import _main


def main() -> int:
    return _main()


if __name__ == "__main__":
    raise SystemExit(main())
