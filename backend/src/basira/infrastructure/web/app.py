"""The web application: one WebSocket for the phone, open only to the paired phone."""

import hmac
import logging
import secrets
import threading
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from pathlib import Path

import anyio
from fastapi import FastAPI, Request, Response, WebSocket
from fastapi.staticfiles import StaticFiles
from pydantic import ValidationError
from starlette.websockets import WebSocketDisconnect

from basira.application.ports import Clock
from basira.domain.alert import DistanceWords
from basira.infrastructure.settings import ServerSettings
from basira.infrastructure.web.protocol import parse_hello, ready_message
from basira.infrastructure.web.session import (
    CLOSE_BUSY,
    CLOSE_POLICY,
    CLOSE_TIMEOUT,
    CLOSE_UNAUTHORIZED,
    Session,
    SessionClosedError,
    SessionProcessor,
    close,
)

_MS_PER_S = 1000

# Only files from this laptop may run, load or connect: no inline script, no other website.
_PAGE_POLICY = "; ".join(
    [
        "default-src 'self'",
        "script-src 'self'",
        "style-src 'self'",
        "font-src 'self'",
        "img-src 'self' data: blob:",
        "media-src 'self' blob:",
        "connect-src 'self'",
        "object-src 'none'",
        "base-uri 'none'",
        "form-action 'none'",
        "frame-ancestors 'none'",
    ]
)
_PROTECTIONS = {
    "Content-Security-Policy": _PAGE_POLICY,
    # The page may use the camera. Nothing else may, and the page needs nothing else.
    "Permissions-Policy": "camera=(self), microphone=(), geolocation=(), payment=(), usb=()",
    "Referrer-Policy": "no-referrer",
    "X-Content-Type-Options": "nosniff",
    # An old page could talk to a newer laptop with an older protocol.
    "Cache-Control": "no-store",
}

_logger = logging.getLogger(__name__)


def create_app(
    settings: ServerSettings,
    *,
    token: str,
    allowed_origins: set[str],
    new_processor: Callable[[], SessionProcessor],
    distance_words: DistanceWords,
    clock: Clock,
    page_dir: Path | None = None,
) -> FastAPI:
    """`new_processor` builds the memory of one session. It may share the models.

    `page_dir` is the built phone app. The laptop serves it, so the page and the socket share
    one origin, and the origin check of the socket keeps working.
    """
    if page_dir is not None and not (page_dir / "index.html").is_file():
        msg = f"no phone app in {page_dir}: run `npm --prefix frontend run build` first"
        raise FileNotFoundError(msg)
    stopping = threading.Event()
    counts = {"waiting": 0, "active": 0}
    # One image in the models at a time: the GPU is shared, and order matters.
    limiter: list[anyio.CapacityLimiter] = []

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        limiter.append(anyio.CapacityLimiter(1))
        yield
        stopping.set()

    # No documentation pages: they would only show the server to strangers.
    app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
    app.state.stopping = stopping

    @app.middleware("http")
    async def protect(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        response = await call_next(request)
        response.headers.update(_PROTECTIONS)
        return response

    @app.websocket("/ws")
    async def phone(websocket: WebSocket) -> None:
        session_id = secrets.token_hex(3)
        # Browsers always send the origin of the page. Another website gets a refusal at once.
        if websocket.headers.get("origin") not in allowed_origins:
            _logger.warning("session=%s refused: unknown origin", session_id)
            await websocket.close(code=CLOSE_POLICY)
            return
        if counts["waiting"] >= settings.max_waiting_connections:
            _logger.warning("session=%s refused: too many waiting connections", session_id)
            await websocket.close(code=CLOSE_POLICY)
            return

        await websocket.accept()
        counts["waiting"] += 1
        try:
            await _pair(websocket, settings, token)
        except SessionClosedError as closed:
            await close(websocket, closed.code, closed.reason, session_id)
            return
        except WebSocketDisconnect:
            _logger.info("session=%s phone left before pairing", session_id)
            return
        finally:
            counts["waiting"] -= 1

        if counts["active"] >= settings.max_sessions:
            await close(websocket, CLOSE_BUSY, "busy", session_id)
            return
        counts["active"] += 1
        try:
            _logger.info("session=%s paired", session_id)
            session = Session(
                websocket,
                session_id=session_id,
                settings=settings,
                processor=new_processor(),
                clock=clock,
                model_limiter=limiter[0],
                stopping=stopping,
            )
            await session.send(ready_message(distance_words))
            await session.run()
        finally:
            counts["active"] -= 1

    if page_dir is not None:
        # Mounted last: the socket route above is matched first.
        app.mount("/", StaticFiles(directory=page_dir, html=True), name="page")
    return app


async def _pair(websocket: WebSocket, settings: ServerSettings, token: str) -> None:
    try:
        with anyio.fail_after(settings.hello_timeout_ms / _MS_PER_S):
            message = await websocket.receive()
    except TimeoutError:
        raise SessionClosedError(CLOSE_TIMEOUT, "no_hello") from None
    if message["type"] == "websocket.disconnect":
        raise WebSocketDisconnect(message.get("code", 1000))
    text = message.get("text")
    if text is None:
        raise SessionClosedError(CLOSE_UNAUTHORIZED, "bad_hello")
    try:
        hello = parse_hello(text)
    except ValidationError:
        raise SessionClosedError(CLOSE_UNAUTHORIZED, "bad_hello") from None
    # Constant time, so the time of the answer says nothing about the code.
    if not hmac.compare_digest(hello.token.encode(), token.encode()):
        raise SessionClosedError(CLOSE_UNAUTHORIZED, "bad_token")
