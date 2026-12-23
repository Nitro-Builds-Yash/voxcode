"""Protects the local API from other websites and (optionally) other users.

* DNS rebinding: a website can point its own domain at 127.0.0.1, so its
  pages become "same origin" with this server. Requests must therefore be
  addressed to localhost / 127.0.0.1 / ::1 / HOST or an ALLOWED_HOSTS name.
* Cross-site requests: a page on any website can make your browser send
  requests to http://localhost:8000. Requests carrying an Origin header that
  is neither the server's own origin nor in ALLOWED_ORIGINS are rejected.
  Clients without a browser (VS Code extension, curl) send no Origin.
* API_TOKEN: when set, every request except /health and static files must
  carry `X-VoxCode-Token` (WebSockets may use `?token=`). The web pages embed
  the token for their own scripts, so they are protected too: open one as
  `/?token=...` once and a SameSite=Strict cookie lets later page loads
  through. The cookie is only accepted for pages, never for API calls.
"""

from __future__ import annotations

import hmac
import json
from http.cookies import SimpleCookie
from urllib.parse import parse_qs, quote, unquote, urlencode

from voxcode.config.settings import settings

_OPEN_PATHS = ("/health", "/static/", "/favicon.ico")
_PAGE_PREFIXES = ("/review/", "/crew/", "/flow/")
_PAGE_EXACT = {"/", "/review", "/crew", "/flow", "/search", "/map"}
_COOKIE = "voxcode_token"


class LocalSecurityMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] not in ("http", "websocket"):
            return await self.app(scope, receive, send)

        # ASGI header values are bytes in latin-1; decoding as UTF-8 would raise on odd input.
        headers = {k.decode("latin-1").lower(): v.decode("latin-1") for k, v in scope.get("headers", [])}
        path = scope.get("path", "")

        if not _host_allowed(headers.get("host", "")):
            return await _deny(
                scope, receive, send, 421, "Requests must be addressed to localhost (see ALLOWED_HOSTS)"
            )

        origin = headers.get("origin")
        if origin and not _origin_allowed(origin, headers.get("host", ""), scope):
            return await _deny(scope, receive, send, 403, f"Origin {origin} is not allowed")

        if settings.API_TOKEN and not path.startswith(_OPEN_PATHS):
            is_page = scope["type"] == "http" and (path in _PAGE_EXACT or path.startswith(_PAGE_PREFIXES))
            query = parse_qs(scope.get("query_string", b"").decode("latin-1"))
            query_token = query.get("token", [""])[0]
            websocket = scope["type"] == "websocket"
            if (
                _token_ok(headers.get("x-voxcode-token", ""))
                or (websocket and _token_ok(query_token))
                or (is_page and _token_ok(_cookie(headers.get("cookie", ""))))
            ):
                pass
            elif is_page and scope["method"] == "GET" and _token_ok(query_token):
                return await _set_cookie_and_redirect(scope, receive, send, path, query)
            elif is_page:
                return await _deny(
                    scope, receive, send, 401, "Open this page as /?token=<API_TOKEN> (see API_TOKEN)"
                )
            else:
                return await _deny(scope, receive, send, 401, "Missing or invalid X-VoxCode-Token")

        return await self.app(scope, receive, send)


def _token_ok(supplied: str) -> bool:
    # Compare bytes: compare_digest raises TypeError on non-ASCII str, which would turn a bad token into a 500.
    return bool(supplied) and hmac.compare_digest(supplied.encode(), settings.API_TOKEN.encode())


def _cookie(header: str) -> str:
    try:
        jar = SimpleCookie()
        jar.load(header)
    except Exception:  # malformed Cookie header
        return ""
    morsel = jar.get(_COOKIE)
    return unquote(morsel.value) if morsel else ""


async def _set_cookie_and_redirect(scope, receive, send, path: str, query: dict) -> None:
    rest = [(k, v) for k, vs in query.items() if k != "token" for v in vs]
    location = path + (f"?{urlencode(rest)}" if rest else "")
    secure = "; Secure" if scope.get("scheme") == "https" else ""
    cookie = f"{_COOKIE}={quote(settings.API_TOKEN, safe='')}; Path=/; HttpOnly; SameSite=Strict{secure}"
    await send(
        {
            "type": "http.response.start",
            "status": 303,
            "headers": [
                (b"location", location.encode("latin-1", "ignore")),
                (b"set-cookie", cookie.encode("latin-1")),
                (b"cache-control", b"no-store"),
                (b"content-length", b"0"),
            ],
        }
    )
    await send({"type": "http.response.body", "body": b""})


_LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}


def _host_allowed(host_header: str) -> bool:
    allowed = settings.allowed_hosts
    if "*" in allowed:
        return True
    host = host_header.strip().lower()
    if host.startswith("["):  # [::1]:8000
        host = host[1 : host.find("]")] if "]" in host else host
    elif host.count(":") == 1:
        host = host.split(":", 1)[0]
    if not host:
        return True  # HTTP/1.0 clients without Host can't be a browser rebinding attack
    configured = settings.HOST.lower()
    wildcard = configured in ("0.0.0.0", "::")  # nosec B104: a comparison, not a bind
    return host in _LOCAL_HOSTS or host in allowed or (not wildcard and host == configured)


def _origin_allowed(origin: str, host: str, scope) -> bool:
    if origin in settings.allowed_origins:
        return True
    scheme = "https" if scope.get("scheme") in ("https", "wss") else "http"
    return origin == f"{scheme}://{host}"


async def _deny(scope, receive, send, status: int, message: str):
    if scope["type"] == "websocket":
        await send({"type": "websocket.close", "code": {403: 4403, 401: 4401}.get(status, 4400)})
        return
    body = json.dumps({"detail": message}).encode()
    await send(
        {
            "type": "http.response.start",
            "status": status,
            "headers": [(b"content-type", b"application/json"), (b"content-length", str(len(body)).encode())],
        }
    )
    await send({"type": "http.response.body", "body": body})
