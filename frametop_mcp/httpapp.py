"""Streamable HTTP plus GET /healthz. Bearer on every path except /healthz."""
from __future__ import annotations

from starlette.applications import Starlette
from starlette.middleware import Middleware
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.routing import Mount, Route
from starlette.types import ASGIApp

from . import __version__
from .auth import check_bearer


class BearerGate(BaseHTTPMiddleware):
    def __init__(self, app: ASGIApp, token: str):
        super().__init__(app)
        self.token = token

    async def dispatch(self, request: Request, call_next):
        if request.url.path == "/healthz":
            return await call_next(request)
        header = request.headers.get("authorization")
        if not check_bearer(header, self.token):
            return Response(status_code=401, headers={"WWW-Authenticate": "Bearer"})
        return await call_next(request)


def wrap_http(inner: ASGIApp, token: str, version: str = __version__) -> Starlette:
    async def healthz(_request: Request) -> JSONResponse:
        return JSONResponse({"ok": True, "version": version})

    # A mounted app's lifespan is not run by the parent, and the Streamable HTTP
    # session manager only starts in its app's lifespan. Run the inner one here.
    lifespan = getattr(getattr(inner, "router", None), "lifespan_context", None)
    return Starlette(
        routes=[
            Route("/healthz", healthz, methods=["GET"]),
            Mount("/", app=inner),
        ],
        middleware=[Middleware(BearerGate, token=token)],
        lifespan=lifespan,
    )


def mcp_http_app(server, token: str, version: str = __version__) -> Starlette:
    """FastMCP.streamable_http_app() wrapped with bearer auth and /healthz."""
    inner = server.streamable_http_app()
    return wrap_http(inner, token, version)


def serve_http(app, host: str, port: int) -> None:
    import uvicorn
    uvicorn.run(app, host=host, port=port, log_level="warning")
