"""FastAPI application factory, startup lifespan, middleware, and API router wiring."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from pathlib import Path
from typing import AsyncIterator

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.api.admin import router as admin_router
from app.api.ask import router as ask_router
from app.api.audio import router as audio_router
from app.api.feedback import router as feedback_router
from app.api.health import router as health_router
from app.api.languages import router as languages_router
from app.api.schemas import AskResponse
from app.api.sources import router as sources_router
from app.core.cache import BoundedTTLCache
from app.core.errors import register_exception_handlers
from app.core.languages import load_language_registry
from app.core.logging import configure_logging
from app.core.middleware import RequestIdMiddleware
from app.core.rate_limit import SlidingWindowRateLimiter
from app.core.settings import Settings, get_settings
from app.db.connection import run_migrations
from app.generation.generator import GroundedGenerator
from app.generation.llm import create_llm_provider
from app.ingestion.build_index import IndexMetadata, verify_index_integrity
from app.ingestion.manifest import ManifestEntry, load_manifest
from app.retrieval.store import VectorStore
from app.safety.emergency import load_safety_configs
from app.safety.guardrails import SafetyGuardrails
from app.speech.tts import SpeechSynthesizer

logger = logging.getLogger("app.main")


def _load_index_and_store(
    index_dir: Path,
    settings: Settings,
) -> tuple[str, int, VectorStore | None]:
    meta_path = index_dir / "index_meta.json"
    if not meta_path.exists():
        return ("unbuilt", 0, None)

    meta: IndexMetadata = verify_index_integrity(index_dir)
    can_load_store = (
        meta.embedding_provider != "local" or (index_dir / "local_embedder.pkl").exists()
    )
    store = VectorStore.from_index_dir(index_dir, settings=settings) if can_load_store else None
    return (meta.kb_version, meta.chunk_count, store)


def _load_manifest_map(sources_dir: Path) -> dict[str, ManifestEntry]:
    manifest_path = sources_dir / "manifest.yaml"
    if not manifest_path.exists():
        return {}
    return {entry.source_id: entry for entry in load_manifest(manifest_path)}


def create_app(settings: Settings | None = None) -> FastAPI:
    """Create and configure the FastAPI application instance."""
    cfg = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app_instance: FastAPI) -> AsyncIterator[None]:
        configure_logging(cfg.log_level)

        config_dir = cfg.resolve_path(cfg.config_dir)
        registry = load_language_registry(config_dir / "languages.yaml")
        safety_configs = load_safety_configs(config_dir / "safety")

        db_path = cfg.resolve_path(cfg.database_path)
        applied = run_migrations(db_path)

        index_dir = cfg.resolve_path(cfg.index_dir)
        kb_version, total_chunks, vector_store = _load_index_and_store(index_dir, cfg)
        manifest_map = _load_manifest_map(cfg.resolve_path(cfg.sources_dir))

        llm_provider = create_llm_provider(cfg)

        app_instance.state.settings = cfg
        app_instance.state.language_registry = registry
        app_instance.state.safety_guardrails = SafetyGuardrails(registry, safety_configs)
        app_instance.state.kb_version = kb_version
        app_instance.state.total_chunks = total_chunks
        app_instance.state.vector_store = vector_store
        app_instance.state.manifest_map = manifest_map
        app_instance.state.rate_limiter = SlidingWindowRateLimiter()
        app_instance.state.answer_cache = BoundedTTLCache[AskResponse](
            max_size=cfg.answer_cache_size,
            ttl_seconds=cfg.answer_cache_ttl_seconds,
        )
        app_instance.state.answer_text_store = BoundedTTLCache[tuple[str, str]](
            max_size=cfg.answer_cache_size,
            ttl_seconds=3600,
        )
        app_instance.state.synthesizer = SpeechSynthesizer(
            max_chars=cfg.tts_max_chars,
            gemini_api_key=cfg.gemini_api_key,
            gemini_model=cfg.tts_gemini_model,
            gemini_voice=cfg.tts_gemini_voice,
            timeout_seconds=cfg.tts_timeout_seconds,
        )
        app_instance.state.generator = GroundedGenerator(
            llm_provider=llm_provider,
            manifest_map=manifest_map,
        )

        logger.info(
            "startup_complete",
            extra={
                "extra_fields": {
                    "languages": list(registry.languages.keys()),
                    "applied_migrations": applied,
                    "kb_version": kb_version,
                    "total_chunks": total_chunks,
                    "vector_store_loaded": vector_store is not None,
                }
            },
        )
        yield

    application = FastAPI(
        title="Multilingual Health FAQ Assistant API",
        version=cfg.app_version,
        lifespan=lifespan,
    )
    application.add_middleware(RequestIdMiddleware)
    if cfg.cors_origins_list:
        application.add_middleware(
            CORSMiddleware,
            allow_origins=cfg.cors_origins_list,
            allow_credentials=True,
            allow_methods=["*"],
            allow_headers=["*"],
        )

    register_exception_handlers(application)
    application.include_router(health_router)
    application.include_router(languages_router)
    application.include_router(ask_router)
    application.include_router(feedback_router)
    application.include_router(audio_router)
    application.include_router(sources_router)
    application.include_router(admin_router)

    dist_dir = cfg.resolve_path(Path("frontend/dist"))
    index_html = dist_dir / "index.html"
    assets_dir = dist_dir / "assets"
    if assets_dir.exists():
        application.mount("/assets", StaticFiles(directory=assets_dir), name="frontend-assets")
    if index_html.exists():

        @application.get("/", include_in_schema=False)
        def serve_spa_index() -> FileResponse:
            """Serve built single-page frontend root."""
            return FileResponse(index_html)

    return application


app = create_app()
