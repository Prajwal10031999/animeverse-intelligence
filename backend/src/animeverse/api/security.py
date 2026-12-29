"""Local-server protections: Host allow-list (DNS-rebinding), CSRF guard for mutations, security headers."""

from __future__ import annotations

from starlette.types import ASGIApp, Message, Receive, Scope, Send

from .errors import error_response

CLIENT_HEADER = b"x-animeverse-client"
MUTATING = {"POST", "PUT", "PATCH", "DELETE"}
CSP = (
    "default-src 'self'; img-src 'self' data: https://s4.anilist.co https://img.anili.st "
    "https://cdn.myanimelist.net https://media.kitsu.io https://media.kitsu.app https://upload.wikimedia.org; "
    "style-src 'self' 'unsafe-inline'; font-src 'self'; "
    "script-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
)
MAX_BODY = 256_000


class SecurityMiddleware:
    def __init__(self, app: ASGIApp, allowed_hosts: set[str], allowed_origins: set[str]):
        self.app = app
        self.allowed_hosts = allowed_hosts
        self.allowed_origins = allowed_origins

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        headers = {k.lower(): v for k, v in scope.get("headers", [])}
        host = headers.get(b"host", b"").decode("latin-1").lower()
        if host not in self.allowed_hosts:
            await error_response(
                421, "host_not_allowed", "This server only answers requests addressed to the local host."
            )(scope, receive, send)
            return
        path = scope.get("path", "")
        method = scope.get("method", "GET")
        if path.startswith("/api/") and method in MUTATING:
            origin = headers.get(b"origin", b"").decode("latin-1").rstrip("/")
            if origin and origin not in self.allowed_origins:
                await error_response(403, "origin_not_allowed", "Cross-origin changes are not allowed.")(
                    scope, receive, send
                )
                return
            if headers.get(CLIENT_HEADER) != b"web":
                await error_response(
                    403, "missing_client_header", "Mutating requests must include the X-AnimeVerse-Client: web header."
                )(scope, receive, send)
                return
            length = headers.get(b"content-length")
            if length and length.isdigit() and int(length) > MAX_BODY:
                await error_response(413, "payload_too_large", "Request body is too large.")(scope, receive, send)
                return

        async def send_with_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                extra = [
                    (b"x-content-type-options", b"nosniff"),
                    (b"referrer-policy", b"no-referrer"),
                    (b"x-frame-options", b"DENY"),
                    (b"cross-origin-opener-policy", b"same-origin"),
                ]
                ctype = dict(message.get("headers", [])).get(b"content-type", b"")
                if ctype.startswith(b"text/html"):
                    extra.append((b"content-security-policy", CSP.encode()))
                if path.startswith("/api/"):
                    extra.append((b"cache-control", b"no-store"))
                message["headers"] = list(message.get("headers", [])) + extra
            await send(message)

        await self.app(scope, receive, send_with_headers)
