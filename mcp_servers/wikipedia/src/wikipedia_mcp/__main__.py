"""Entry point: `wikipedia-mcp` or `python -m wikipedia_mcp` (stdio transport)."""

from __future__ import annotations

import logging
import sys


def main() -> None:
    # stdout carries JSON-RPC; every log line must go to stderr.
    logging.basicConfig(
        level=logging.INFO, stream=sys.stderr, format="%(asctime)s %(levelname)s %(name)s: %(message)s"
    )
    from .server import build_server

    server = build_server()
    try:
        server.run("stdio")
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
