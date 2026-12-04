"""Engine wiring and the ASGI application."""

from __future__ import annotations

import asyncio
import functools
import os
import contextlib
import getpass
import logging
import re
import time
from collections.abc import AsyncIterator, Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, TypeVar

from starlette.applications import Starlette
from starlette.middleware import Middleware
from starlette.requests import Request
from starlette.responses import FileResponse, JSONResponse, PlainTextResponse, Response
from starlette.routing import Route
from starlette.types import ASGIApp, Receive, Scope, Send

from . import agent as _agent_pkg  # noqa: F401  (registers tools)
from .agent.harness import Agent
from .agent.tools import ToolContext, registry
from .analysis import Analysis
from .analysis.overview import Overview
from .analysis.review import Review
from .analysis.operations import Operations
from .analysis.statements import Statements
from .channels.service import Channels
from .close import Close
from .config import VERSION, Settings
from .costcentres import CostCentres
from .db import Database, dumps, new_id, now
from .events import EventHub
from .metrics import Metrics, watch_event_loop
from .health import CACHE_SECONDS, log_line, readiness, response_body
from .files.service import Files
from .knowledge.base import Knowledge
from .llm.base import Usage
from .mail import Mailer
from .mcp_client import MCPManager
from .memory import Memory
from .security import SecretBox, SecretStore
from .storage import UPLOAD, StorageGate, build_storage
from .web import ROLES
from .webhooks import Webhooks
from .workflows.engine import Workflows

log = logging.getLogger("desk")

READ_POOL_THREADS = 8
T = TypeVar("T")
SHUTDOWN_DRAIN_SECONDS = 10.0   # how long a shutdown waits for work running in threads before closing the database


async def _mcp_tools(ctx: ToolContext) -> list[Any]:
    return await ctx.engine.mcp.tools_for(ctx)


registry.provider(_mcp_tools)



class Engine:
    def __init__(self, settings: Settings, *, http_transport: Any = None, mcp_http_transport: Any = None) -> None:
        self.settings = settings
        self.db = Database(settings.db_path)
        self.secrets = SecretStore(self.db, SecretBox(settings.master_key))
        self.events = EventHub()
        self.metrics = Metrics()
        # Database reads the agent loop hands off (context, history, tool availability) get their own small pool, so
        # slow or hung tools in the default pool cannot starve every other conversation's preparation.
        self.read_pool = ThreadPoolExecutor(max_workers=READ_POOL_THREADS, thread_name_prefix="desk-read")
        self.offload_reads = os.environ.get("DESK_AGENT_OFFLOAD_READS", "1").strip().lower() not in {"0", "false", "no"}
        self.tools = registry
        if settings.sealed:   # nothing leaves the private network, whatever code asks (egress.py)
            # internal addresses are what a sealed server talks to, and checking a public name would be a DNS lookup
            # out; stdio MCP servers would be processes with their own network access
            import dataclasses
            settings = dataclasses.replace(settings, allow_private_network_urls=True, allow_stdio_mcp=False)
            self.settings = settings
            from .egress import SealedTransport
            http_transport = SealedTransport(http_transport, frozenset(settings.egress_allow))
            mcp_http_transport = SealedTransport(mcp_http_transport, frozenset(settings.egress_allow))
        elif not settings.allow_private_network_urls:
            # a Team Server: user-supplied URLs are judged again at every connection, not only when they are saved
            from .egress import PrivateNetworkGuard
            exempt = frozenset(settings.egress_allow) | self._storage_hosts(settings)
            http_transport = PrivateNetworkGuard(http_transport, exempt)
            mcp_http_transport = PrivateNetworkGuard(mcp_http_transport, exempt)
        self.http_transport = http_transport
        self.mcp_http_transport = mcp_http_transport
        from .approvals import Approvals
        self.approvals = Approvals(self)
        self.agent = Agent(self)
        self._observe_process()
        self.workflows = Workflows(self)
        self.channels = Channels(self)
        self.mcp = MCPManager(self)
        self.knowledge = Knowledge(self)
        self.storage = build_storage(settings, transport=http_transport)
        # Asked before a workspace's bytes are kept (see ``admit`` and ``keep``). Empty here: an installation that
        # runs the Desk itself has no limit of ours. An edition with plans registers its storage allowance.
        self.storage_gates: list[StorageGate] = []
        self.files = Files(self)
        self.mailer = Mailer.from_env()
        if settings.sealed and self.mailer.host:
            from .egress import host_internal
            if not host_internal(self.mailer.host, frozenset(settings.egress_allow)):
                log.warning("DESK_SEALED: e-mail is off because DESK_SMTP_HOST %s is outside the private network",
                            self.mailer.host)
                self.mailer = Mailer()   # not configured: the app shows links instead of sending e-mail
        self.memory = Memory(self)
        self.costcentres = CostCentres(self)
        self.analysis = Analysis(self)
        self.overview = Overview(self)
        self.review = Review(self)
        self.statements = Statements(self)
        self.operations = Operations(self)
        self.webhooks = Webhooks(self)
        self.close = Close(self)
        from .embedded.gateway import Embedded
        self.embedded = Embedded(self)
        self.mcp_server_lifespan: Any = None
        self._background: list[asyncio.Task[None]] = []
        # When the scheduler last came round, on the monotonic clock. The loop swallows every exception to stay
        # alive, so it does not die by raising: it dies by awaiting something that never returns, and a
        # heartbeat is the only thing that tells the difference between that and a quiet few minutes.
        self.scheduler_beat: float | None = None

    @staticmethod
    def _storage_hosts(settings: Settings) -> frozenset[str]:
        """The S3 endpoint is the operator's own service (often MinIO on the Compose network)."""
        from urllib.parse import urlparse

        host = urlparse(str(settings.storage.get("endpoint") or "")).hostname if settings.storage.get("kind") == "s3" else None
        return frozenset({host.lower()}) if host else frozenset()

    # -- start-up ------------------------------------------------------------------------------
    def bootstrap(self) -> None:
        self.settings.files_dir.mkdir(parents=True, exist_ok=True)
        self.db.migrate()
        if self.settings.is_desktop and not self.db.one("SELECT id FROM users WHERE is_local = 1"):
            try:
                name = getpass.getuser().title()
            except Exception:  # pragma: no cover
                name = "Me"
            self.db.insert("users", {"id": new_id("u_"), "email": "me@this-computer.local", "name": name or "Me",
                                     "password_hash": None, "is_local": 1, "created_at": now()})
        # runs that were mid-flight when the engine stopped
        self.db.execute("UPDATE agent_runs SET status = 'error', error = 'Interrupted by a restart.' "
                        "WHERE status = 'running'")

    def _observe_process(self) -> None:
        from .metrics import process_cpu_seconds, process_rss_bytes
        m, started = self.metrics, time.time()
        m.gauge("desk_up", lambda: 1)
        m.gauge("desk_process_start_time_seconds", lambda: started)
        m.gauge("desk_process_resident_memory_bytes", process_rss_bytes)
        m.gauge("desk_process_cpu_seconds_total", process_cpu_seconds)
        m.gauge("desk_db_connections", lambda: len(self.db._all))
        m.gauge("desk_agent_runs_active", lambda: sum(1 for t in self.agent.tasks.values() if not t.done()))
        self.db.observer = lambda kind, seconds: m.observe("desk_db_query_seconds", seconds, kind=kind)

    async def read(self, fn: Callable[..., T], *args: Any) -> T:
        """Runs a blocking database read in the engine's read pool and returns its result. DESK_AGENT_OFFLOAD_READS=0
        runs it on the event loop instead (the previous behaviour: a little less CPU per turn on a fast disk, but a
        slow database then stalls every conversation)."""
        if not self.offload_reads:
            return fn(*args)
        return await asyncio.get_running_loop().run_in_executor(self.read_pool, functools.partial(fn, *args))

    def background_failed(self, kind: str) -> None:
        self.metrics.inc("desk_background_failures_total", kind=kind)

    async def start_background(self) -> None:
        info = await self.storage.check()
        log.info("file storage: %s %s", self.storage.describe(), info)
        await self.workflows.resume_interrupted()
        await self.knowledge.resume()
        self._background.append(asyncio.get_running_loop().create_task(self._scheduler()))
        self._background.append(asyncio.get_running_loop().create_task(watch_event_loop(self.metrics)))

    async def stop_background(self) -> None:
        for t in self._background:
            t.cancel()
        for t in self._background:
            with contextlib.suppress(BaseException):
                await t
        await self.mcp.shutdown()
        # Work handed to threads (database reads of the agent loop and of offloaded tools) may still be running.
        # Closing a SQLite connection that another thread is using crashes the process, so let that work finish
        # first; if it does not finish in time, leave the connections to the process exit rather than risk it.
        try:
            # the timeout is applied outside: shutdown_default_executor(timeout=...) only warns and carries on
            loop = asyncio.get_running_loop()

            async def drain() -> None:
                await loop.run_in_executor(None, functools.partial(self.read_pool.shutdown, wait=True))
                await loop.shutdown_default_executor()
            await asyncio.wait_for(asyncio.shield(drain()), SHUTDOWN_DRAIN_SECONDS)
        except Exception:  # noqa: BLE001 -- a shutdown must always get as far as it can
            log.warning("worker threads still busy after %ss; database connections left to the process exit",
                        SHUTDOWN_DRAIN_SECONDS, exc_info=True)
            return
        self.db.close()

    async def _scheduler(self) -> None:
        tick = 0
        while True:
            self.scheduler_beat = time.monotonic()
            try:
                await self.channels.poll_telegram_once()
                await self.webhooks.deliver_pending()
                if tick % 5 == 0:
                    await self.workflows.tick()
                if tick % 100 == 0:
                    await self.workflows.poll_email()
                if tick % 1200 == 600:
                    await self._daily_syncs()
                if tick % 200 == 100:
                    await self.knowledge.sync_all_drive()
                if tick % 1200 == 300:   # about every hour: keep the write-ahead log from growing between restarts
                    self.db.checkpoint()
            except asyncio.CancelledError:
                raise
            except Exception:  # pragma: no cover - keep the scheduler alive
                log.exception("scheduler tick failed")
                self.background_failed("scheduler")
            tick += 1
            await asyncio.sleep(3)

    async def _daily_syncs(self) -> None:
        from .connectors.accounting import ACCOUNTING_PROVIDERS, is_push, sync_connection

        cutoff = now() - 24 * 3600
        for conn in self.db.all("SELECT * FROM connections WHERE status = 'connected'"):
            if conn["provider"] in ACCOUNTING_PROVIDERS and not is_push(conn) and (conn["last_sync_at"] or 0) < cutoff:
                try:
                    await sync_connection(self, conn)
                except Exception:  # pragma: no cover
                    log.exception("scheduled sync failed for %s", conn["id"])
                    self.background_failed("accounting_sync")

    # -- the one way a workspace's bytes reach file storage --------------------------------------
    def admit(self, workspace_id: str, size: int, kind: str = UPLOAD) -> None:
        """Ask every gate whether this workspace may keep ``size`` more bytes. A gate that refuses raises, and its
        error is what the person sees.

        Every path that takes a file from a person calls this first, before it parses anything or writes a row, so
        that a refusal leaves nothing behind. ``keep`` asks again as the bytes are written. A gate is therefore a
        question, not a reservation: it may be asked twice about the same bytes and must not count them twice."""
        for gate in self.storage_gates:
            gate(workspace_id, size, kind)

    async def keep(self, workspace_id: str, key: str, data: bytes, content_type: str = "application/octet-stream",
                   *, kind: str = UPLOAD) -> None:
        """Keep bytes for a workspace. Nothing else in the engine writes to file storage: a new place that stores
        a customer's file goes through here, and so through the gates, or ``tests/test_storage_one_way_in.py``
        fails. ``kind`` is ``UPLOAD`` for what a person or a connected system brought in and ``GENERATED`` for what
        the product built from data that was already here."""
        parts = key.split("/")
        if len(parts) < 3 or parts[1] != workspace_id:
            raise ValueError(f"storage key {key!r} is not under workspace {workspace_id!r}")
        self.admit(workspace_id, len(data), kind)
        await self.storage.put(key, data, content_type)

    # -- shared services -----------------------------------------------------------------------
    def audit(self, workspace_id: str | None, user_id: str | None, action: str, target: str | None = None,
              detail: Any = None, *, resource_type: str | None = None, decision: str | None = None,
              approval_id: str | None = None, result: str | None = None, request_id: str | None = None) -> str:
        """Writes one immutable security audit entry and returns its event id (see ``desk_engine.audit``)."""
        from . import audit as audit_mod

        event_id = audit_mod.new_event_id()
        clean = audit_mod.sanitize(detail) if detail is not None else None
        self.db.insert("audit_log", {"event_id": event_id, "workspace_id": workspace_id, "user_id": user_id,
                                     "action": action, "target": (target or None) and str(target)[:200],
                                     "resource_type": resource_type, "decision": decision, "approval_id": approval_id,
                                     "result": result, "request_id": request_id or audit_mod.current_request_id.get(),
                                     "detail": dumps(clean) if clean is not None else None, "created_at": now()})
        try:
            self.webhooks.emit(workspace_id, user_id, action, target, clean)
        except Exception:  # pragma: no cover - a webhook must never break the action that was audited
            log.exception("outgoing webhook could not be queued")
            self.background_failed("webhook_queue")
        return event_id

    def record_usage(self, ws_id: str, provider_id: str, model: str, usage: Usage, source: str) -> None:
        self.db.insert("usage", {"workspace_id": ws_id, "provider_id": provider_id, "model": model,
                                 "input_tokens": usage.input_tokens, "output_tokens": usage.output_tokens,
                                 "cache_read": usage.cache_read, "cache_write": usage.cache_write,
                                 "source": source, "created_at": now()})

    def notify(self, ws_id: str, user_id: str | None, kind: str, title: str, link: str | None = None) -> None:
        if not user_id:
            return
        self.db.insert("notifications", {"id": new_id("n_"), "workspace_id": ws_id, "user_id": user_id, "kind": kind,
                                         "title": title[:300], "link": link, "created_at": now()})
        self.events.publish(f"user:{user_id}", {"type": "notification", "title": title[:300], "link": link})

    def notify_role(self, ws_id: str, min_role: str, kind: str, title: str, link: str | None = None,
                    exclude: str | None = None) -> None:
        allowed = ROLES[ROLES.index(min_role):]
        marks = ",".join("?" for _ in allowed)
        for m in self.db.all(f"SELECT user_id FROM members WHERE workspace_id = ? AND role IN ({marks})",
                             (ws_id, *allowed)):
            if m["user_id"] != exclude:
                self.notify(ws_id, m["user_id"], kind, title, link)

    async def on_agent_run_update(self, run: dict[str, Any]) -> None:
        from .db import loads

        parent = loads(run["state"], {}).get("parent")
        if not parent:
            return
        if parent.get("type") == "workflow_run":
            await self.workflows.on_agent_done(run, parent)
        elif parent.get("type") == "channel":
            await self.channels.on_agent_done(run, parent)


# --- HTTP layer ---------------------------------------------------------------------------------------


class SecurityHeaders:
    """Strict headers for every response; DNS-rebinding guard for the local desktop engine."""

    def __init__(self, app: ASGIApp, engine: Engine) -> None:
        self.app = app
        self.engine = engine

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        if self.engine.settings.is_desktop:
            host = dict(scope.get("headers", [])).get(b"host", b"").decode().split(":")[0]
            if host not in {"127.0.0.1", "localhost"}:
                await PlainTextResponse("Forbidden host", status_code=403)(scope, receive, send)
                return

        async def send_wrapper(message: dict[str, Any]) -> None:
            if message["type"] == "http.response.start":
                headers = message.setdefault("headers", [])
                extra = {
                    b"x-content-type-options": b"nosniff",
                    b"referrer-policy": b"no-referrer",
                    b"x-frame-options": b"DENY",
                    b"cross-origin-opener-policy": b"same-origin",
                    b"permissions-policy": b"camera=(), microphone=(), geolocation=()",
                    b"content-security-policy": (b"default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
                                                 b"img-src 'self' data:; font-src 'self'; connect-src 'self'; "
                                                 b"frame-ancestors 'none'; base-uri 'none'; form-action 'self'; "
                                                 b"object-src 'none'"),
                }
                if self.engine.settings.public_url.startswith("https://"):
                    extra[b"strict-transport-security"] = b"max-age=31536000"
                present = {k.lower() for k, _ in headers}
                headers.extend((k, v) for k, v in extra.items() if k not in present)
            await send(message)

        await self.app(scope, receive, send_wrapper)


def create_app(settings: Settings, *, engine: Engine | None = None) -> Starlette:
    from .mcp_server import build_mcp_app
    from .routes import all_routes, public_routes

    engine = engine or Engine(settings)
    engine.bootstrap()
    mcp_app = build_mcp_app(engine)

    @contextlib.asynccontextmanager
    async def lifespan(app: Starlette) -> AsyncIterator[None]:
        async with contextlib.AsyncExitStack() as stack:
            if engine.mcp_server_lifespan is not None:
                await stack.enter_async_context(engine.mcp_server_lifespan)
            await engine.start_background()
            try:
                yield
            finally:
                await engine.stop_background()

    async def health(request: Request) -> Response:
        """Liveness: the process is running and can answer. Deliberately unchanged and deliberately cheap --
        it takes no lock and reads nothing, so it stays true when everything behind it is broken."""
        return JSONResponse({"status": "ok", "version": VERSION, "mode": settings.mode})

    last_ready: dict[str, str] = {}
    cached: dict[str, Any] = {}

    async def ready(request: Request) -> Response:
        """Readiness: whether the engine can do its work. 503 when it cannot, so an orchestrator takes the
        instance out of rotation instead of sending it requests it will get wrong.

        The body carries a status and a reason code per check and nothing else -- no path, no version, no free
        byte count -- because this route is unauthenticated: a container probe has no credentials to offer. The
        numbers an operator needs are logged instead, once per change of state, so a probe every second does
        not fill the log with the same line.
        """
        mono = time.monotonic()
        if cached and mono - cached["at"] < CACHE_SECONDS:
            status, checks = cached["status"], cached["checks"]
        else:
            status, checks = await readiness(engine, mono)
            cached.update(at=mono, status=status, checks=checks)
        if last_ready.get("status") != status:
            last_ready["status"] = status
            (log.warning if status != "ready" else log.info)("%s", log_line(status, checks))
        return JSONResponse(response_body(status, checks), status_code=200 if status != "unready" else 503)

    routes: list[Any] = [Route("/health", health), Route("/ready", ready), *public_routes(), *all_routes(engine),
                         Route("/mcp", endpoint=mcp_app)]
    ui_dir = settings.ui_dir
    if ui_dir and (ui_dir / "index.html").exists():
        routes.append(Route("/{path:path}", _ui_handler(ui_dir)))
    app = Starlette(routes=routes, lifespan=lifespan, middleware=[Middleware(SecurityHeaders, engine=engine)])
    app.state.engine = engine
    return app


# esbuild writes the content hash into the file name (app-7KQ2W4XJ.js), and that is the only thing that makes a
# year-long `immutable` safe: when the contents change the URL changes with them. A fixed name such as app.css must
# never be sent with it. Doing so pins the bundle in every browser that has ever loaded the app, and `immutable`
# means the browser does not even revalidate -- so no redeploy, image rebuild or restart can reach it. A build made
# in watch mode keeps plain names on purpose, and falls through to `no-cache` here.
_HASHED_ASSET = re.compile(r"assets/[^/]*-[0-9A-Z]{8,}\.[0-9a-zA-Z]+$")


def _is_hashed_asset(rel: str) -> bool:
    return bool(_HASHED_ASSET.match(rel))


def _ui_handler(ui_dir: Path) -> Any:
    root = ui_dir.resolve()

    async def serve(request: Request) -> Response:
        rel = request.path_params.get("path", "")
        if rel.startswith("api/"):
            return JSONResponse({"error": "not_found", "message": "Unknown API path."}, status_code=404)
        candidate = (root / rel).resolve()
        if rel and candidate.is_file() and root in candidate.parents:
            cache = "public, max-age=31536000, immutable" if _is_hashed_asset(rel) else "no-cache"
            return FileResponse(candidate, headers={"cache-control": cache})
        return FileResponse(root / "index.html", headers={"cache-control": "no-cache"})

    return serve
