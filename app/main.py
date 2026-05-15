from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.config import get_settings
from app.middleware.correlation import CorrelationMiddleware
from app.middleware.logging_setup import configure as configure_logging
from app.middleware.logging_setup import get_logger

logger = get_logger("banco-demo")


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    configure_logging(settings.log_level)

    _setup_otel(app, settings)

    # Try to create the real DB pool; fall back gracefully so the app starts
    # even without a DB (mock repo is used instead in that case).
    try:
        from psycopg_pool import AsyncConnectionPool

        from lambda_products.service.postgres_repository import PostgresProductRepository

        pool = AsyncConnectionPool(
            conninfo=settings.conninfo,
            min_size=2,
            max_size=10,
            open=False,
        )
        await pool.open(wait=True, timeout=5)
        app.state.db_pool = pool
        app.state.db_repo = PostgresProductRepository(pool, schema=settings.postgres_schema)
        logger.info("db_pool_ready", min_size=2, max_size=10)
    except Exception as e:
        logger.warning("db_pool_unavailable", error=str(e), fallback="mock_repository")
        app.state.db_pool = None
        app.state.db_repo = None

    yield

    if getattr(app.state, "db_pool", None):
        await app.state.db_pool.close()
        logger.info("db_pool_closed")


def _setup_otel(app: FastAPI, settings) -> None:
    try:
        from opentelemetry import trace
        from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
        from opentelemetry.sdk.trace import TracerProvider
        from opentelemetry.sdk.trace.export import ConsoleSpanExporter, SimpleSpanProcessor

        exporter = ConsoleSpanExporter() if settings.otel_exporter == "console" else None
        if exporter:
            provider = TracerProvider()
            provider.add_span_processor(SimpleSpanProcessor(exporter))
            trace.set_tracer_provider(provider)
            FastAPIInstrumentor.instrument_app(app, tracer_provider=provider)
    except Exception:
        pass  # OTel is non-blocking


def create_app() -> FastAPI:
    app = FastAPI(
        title="Customer Products Inquiry API",
        version="1.0.0",
        lifespan=lifespan,
    )

    app.add_middleware(CorrelationMiddleware)

    from app.routers.products import router as products_router
    from app.routers.soap import router as soap_router
    app.include_router(products_router)
    app.include_router(soap_router)

    @app.get("/health")
    async def health(request: Request):
        pool = getattr(request.app.state, "db_pool", None)
        repo = getattr(request.app.state, "db_repo", None)
        db_status = "connected" if pool else "mock"
        return {
            "status": "ok",
            "service": "banco-demo",
            "db": db_status,
            "repo": type(repo).__name__ if repo else "MockProductRepository(fallback)",
        }

    @app.exception_handler(Exception)
    async def global_exception_handler(request: Request, exc: Exception):
        logger.error("unhandled_exception", error=str(exc))
        return JSONResponse(
            status_code=500,
            content={"error": "Error interno del servidor", "code": "SYSTEM_ERROR"},
        )

    return app


app = create_app()
