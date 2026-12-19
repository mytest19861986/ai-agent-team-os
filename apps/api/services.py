"""Application services container (one instance per process)."""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass

from core.agents import AgentService
from core.config import Settings
from core.db import Database
from core.messaging import MessageService
from core.permissions import PermissionService
from core.projects import ProjectService
from core.scheduler import Scheduler
from core.security import SecretBox
from core.workflows import WorkflowEngine
from packages.shared.events import EventBus
from providers.manual import expire_stale_manual_requests
from providers.router import ProviderRouter
from services.backup import BackupService
from services.browser import BrowserManager
from services.coding import CodingService
from services.context import ContextService
from services.documents import DocumentService
from services.evaluation import EvaluationService
from services.memory import MemoryService
from services.messaging import WebhookService
from services.sandbox import SandboxService
from services.telemetry import TraceService
from services.voice import VoiceService

log = logging.getLogger(__name__)


@dataclass
class Services:
    settings: Settings
    db: Database
    bus: EventBus
    crypto: SecretBox
    browser: BrowserManager
    sandbox: SandboxService
    coding: CodingService
    router: ProviderRouter
    scheduler: Scheduler
    messages: MessageService
    permissions: PermissionService
    memory: MemoryService
    context: ContextService
    documents: DocumentService
    agents: AgentService
    projects: ProjectService
    engine: WorkflowEngine
    evaluation: EvaluationService
    traces: TraceService
    backups: BackupService
    webhooks: WebhookService
    voice: VoiceService
    webhook_task: asyncio.Task | None = None

    async def aclose(self) -> None:
        for closer in (
            self.webhooks.aclose,
            self.engine.shutdown,
            self.browser.close,
            self.router.close_all,
            self.db.close,
        ):
            try:
                await closer()
            except BaseException:
                pass


async def build_services(settings: Settings) -> Services:
    settings.ensure_dirs()
    db = Database(settings)
    await db.init()
    bus = EventBus()
    crypto = SecretBox(settings)
    browser = BrowserManager(settings, crypto, bus)
    sandbox = SandboxService(settings, bus)
    coding = CodingService(settings, db, bus)
    router = ProviderRouter(db, crypto, browser, bus, settings)
    scheduler = Scheduler(db, bus, settings)
    messages = MessageService(db, bus, settings)
    permissions = PermissionService(db, bus, settings)
    memory = MemoryService(db, bus, settings)
    context = ContextService(settings)
    documents = DocumentService(db, bus, settings)
    agents = AgentService(db, bus, settings)
    projects = ProjectService(db, bus, settings)
    evaluation = EvaluationService(db, router, settings, bus)
    traces = TraceService(db, settings, bus)
    backups = BackupService(db, settings)
    voice = VoiceService(db, bus, settings)
    webhooks = WebhookService(db, bus, settings, crypto, projects)
    engine = WorkflowEngine(
        db=db,
        settings=settings,
        bus=bus,
        router=router,
        scheduler=scheduler,
        messages=messages,
        permissions=permissions,
        memory=memory,
        context=context,
        coding=coding,
        sandbox=sandbox,
    )
    expired = await expire_stale_manual_requests(db)
    if expired:
        log.warning("expired %s manual requests from a previous process", expired)
    services = Services(
        settings=settings,
        db=db,
        bus=bus,
        crypto=crypto,
        browser=browser,
        sandbox=sandbox,
        coding=coding,
        router=router,
        scheduler=scheduler,
        messages=messages,
        permissions=permissions,
        memory=memory,
        context=context,
        documents=documents,
        agents=agents,
        projects=projects,
        engine=engine,
        evaluation=evaluation,
        traces=traces,
        backups=backups,
        webhooks=webhooks,
        voice=voice,
    )
    webhooks.start()
    return services
