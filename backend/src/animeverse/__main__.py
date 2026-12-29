"""Run the local server: `python -m animeverse` (or the `animeverse` script)."""

from __future__ import annotations

import ipaddress
import logging
import socket
import sys
from logging.handlers import RotatingFileHandler


def main() -> None:
    from .config import Settings

    settings = Settings.from_env()
    # Log to the console window AND to data/logs/server.log (so problems can be diagnosed after the window closes).
    handlers: list[logging.Handler] = [logging.StreamHandler(sys.stderr)]
    try:
        log_dir = settings.data_dir / "logs"
        log_dir.mkdir(parents=True, exist_ok=True)
        handlers.append(
            RotatingFileHandler(log_dir / "server.log", maxBytes=1_000_000, backupCount=2, encoding="utf-8")
        )
    except OSError:
        pass
    logging.basicConfig(
        level=getattr(logging, settings.log_level, logging.INFO),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        handlers=handlers,
    )
    try:
        loopback = settings.host == "localhost" or ipaddress.ip_address(settings.host).is_loopback
    except ValueError:
        loopback = False
    if not loopback:
        print(
            "Refusing to start: ANIMEVERSE_HOST must be a loopback address (127.0.0.1). This development server "
            "is not hardened for network exposure.",
            file=sys.stderr,
        )
        sys.exit(2)
    if _port_in_use(settings.host, settings.port):
        msg = (
            f"Port {settings.port} is already in use - an AnimeVerse server (maybe an older one) is probably still "
            "running. Double-click 'Stop AnimeVerse.cmd', then start again."
        )
        logging.getLogger("animeverse").error(msg)
        print(msg, file=sys.stderr)
        sys.exit(3)
    from . import __version__

    logging.getLogger("animeverse").info("starting AnimeVerse %s on %s:%s", __version__, settings.host, settings.port)
    import uvicorn

    from .api.app import create_app

    print(f"AnimeVerse Intelligence {__version__} at http://{settings.host}:{settings.port}", file=sys.stderr)
    uvicorn.run(
        create_app(settings),
        host=settings.host,
        port=settings.port,
        log_level="info",
        proxy_headers=False,
        server_header=False,
    )


def _port_in_use(host: str, port: int) -> bool:
    """True if something already accepts connections on host:port (Windows can let two servers share a port)."""
    try:
        with socket.create_connection((host if host != "localhost" else "127.0.0.1", port), timeout=1):
            return True
    except OSError:
        return False


if __name__ == "__main__":
    main()
