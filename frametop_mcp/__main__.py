"""ft-mcp: stdio by default, or Streamable HTTP on loopback with a bearer token."""
from __future__ import annotations

import argparse
import os
import signal
import sys
from pathlib import Path

from . import __version__
from .auth import ensure_token, read_token
from .backend import RecordingBackend
from .config import (DEFAULT_CLIENT_ID, DEFAULT_CLIENT_LABEL, DEFAULT_IDLE_S, DEFAULT_TIERS,
                     Settings, default_config_path, default_token_path, parse_http, parse_tiers,
                     settings_from_file)
from .permissions import KillSwitch
from .protocol import encode_kill, encode_unkill
from .server import create_server


def _paths():
    root = Path(__file__).resolve().parents[1]
    if str(root) not in sys.path:
        sys.path.insert(0, str(root))


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Frametop MCP 1.1 (opt-in AI co-pilot)")
    p.add_argument("--http", metavar="[HOST:]PORT[/PATH]",
                   help="Streamable HTTP, loopback if HOST is omitted")
    p.add_argument("--host", help="bind address for --http (loopback unless passed)")
    p.add_argument("--token-file", type=Path, help="bearer token file (never printed)")
    p.add_argument("--init-token", action="store_true",
                   help="create the token file (0600) if it is missing")
    p.add_argument("--tiers", help="comma-separated tiers (default observe,present,space3d,layout)")
    p.add_argument("--config", type=Path, help="mcp.json (default ~/.config/frametop/mcp.json)")
    p.add_argument("--client-id", help="AI cursor id (default mcp)")
    p.add_argument("--client-label", help="AI cursor label (default AI)")
    p.add_argument("--idle-timeout", type=float, metavar="SECONDS",
                   help="ft-aicursor idle fade; 0 disables (default 30, or mcp.json)")
    p.add_argument("--backend", choices=("ftipc", "record"), default="ftipc")
    return p


def settings_from_args(args) -> Settings:
    config_path = args.config or default_config_path()
    file_kw = settings_from_file(config_path)
    tiers = parse_tiers(args.tiers) if args.tiers else file_kw.get("tiers", DEFAULT_TIERS)
    if args.tiers is not None and not tiers:
        raise SystemExit("no recognised tiers")
    http_host = http_port = None
    http_path = "/mcp"
    if args.http:
        http_host, http_port, http_path = parse_http(args.http)
        if args.host:
            http_host = args.host
        if http_host is None:
            http_host = "127.0.0.1"
    if args.idle_timeout is not None:
        idle = args.idle_timeout
    elif "idle_timeout_s" in file_kw:
        idle = file_kw["idle_timeout_s"]
    elif os.environ.get("FT_AICURSOR_IDLE_S"):
        try:
            idle = float(os.environ["FT_AICURSOR_IDLE_S"])
        except ValueError as exc:
            raise ValueError("FT_AICURSOR_IDLE_S must be a number") from exc
    else:
        idle = DEFAULT_IDLE_S
    if not 0 <= float(idle) <= 86400:
        raise ValueError("idle-timeout must be 0..86400")
    return Settings(
        tiers=tiers or DEFAULT_TIERS,
        idle_timeout_s=float(idle),
        client_id=args.client_id or DEFAULT_CLIENT_ID,
        client_label=args.client_label or file_kw.get("client_label", DEFAULT_CLIENT_LABEL),
        token_file=args.token_file or default_token_path(),
        config_path=config_path,
        http_host=http_host,
        http_port=http_port,
        http_path=http_path,
        init_token=bool(args.init_token),
    )


def _backend(kind: str):
    if kind == "record":
        return RecordingBackend()
    from .sockets import FtipcBackend
    return FtipcBackend()


def _wire_signals(kill: KillSwitch, backend) -> None:
    def revoke(*_):
        kill.revoke()
        send = getattr(backend, "aicursor_send", None)
        if send:
            send(encode_kill())

    def allow(*_):
        kill.allow()
        send = getattr(backend, "aicursor_send", None)
        if send:
            send(encode_unkill())

    signal.signal(signal.SIGUSR1, revoke)
    signal.signal(signal.SIGUSR2, allow)
    kill.on_revoke = lambda: send_kill(backend)
    kill.on_allow = lambda: send_unkill(backend)


def send_kill(backend) -> None:
    send = getattr(backend, "aicursor_send", None)
    if send:
        send(encode_kill())


def send_unkill(backend) -> None:
    send = getattr(backend, "aicursor_send", None)
    if send:
        send(encode_unkill())


def main(argv=None) -> int:
    _paths()
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        settings = settings_from_args(args)
    except ValueError as error:
        parser.error(str(error))
    backend = _backend(args.backend)
    kill = KillSwitch()
    _wire_signals(kill, backend)
    server = create_server(
        backend, tiers=settings.tiers, client_id=settings.client_id,
        client_label=settings.client_label, kill=kill,
        host=settings.http_host or "127.0.0.1",
        port=settings.http_port or 8765,
        streamable_http_path=settings.http_path,
        idle_timeout_s=settings.idle_timeout_s,
    )
    if settings.http_port is not None:
        token_path = settings.token_file
        if settings.init_token:
            ensure_token(token_path)
        if not token_path.is_file():
            parser.error("HTTP needs a token file (pass --init-token once)")
        try:
            token = read_token(token_path)
        except ValueError as error:
            parser.error(str(error))
        from .httpapp import mcp_http_app, serve_http
        app = mcp_http_app(server, token, __version__)
        serve_http(app, settings.http_host or "127.0.0.1", settings.http_port)
        return 0
    server.run(transport="stdio")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
