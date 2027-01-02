import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app.core.database import get_engine
from app.core.settings import get_settings
from app.modules.ai.routes import router as ai_router
from app.modules.bookings.routes import router as booking_router
from app.modules.capacity.routes import router as capacity_router
from app.modules.catalogue.routes import router as catalogue_router
from app.modules.channels.dispatch import router as dispatch_router
from app.modules.channels.routes import router as channel_router
from app.modules.crm.followup import router as followup_router
from app.modules.crm.routes import router as crm_router
from app.modules.feedback.routes import router as feedback_router
from app.modules.identity.auth import router as auth_router
from app.modules.identity.scope import router as scope_router
from app.modules.operations.commercial_routes import router as commercial_router
from app.modules.operations.routes import router as operations_router
from app.modules.operations.rule_routes import router as rule_router
from app.modules.operations.view_routes import router as view_router
from app.modules.payments.routes import router as payment_router
from app.modules.quotes.routes import router as quote_router
from app.modules.social.routes import router as social_router
from app.modules.whatsapp.routes import router as whatsapp_router

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    # Validate policy before serving requests; do not connect to DB or providers.
    get_settings()
    try:
        yield
    finally:
        if get_engine.cache_info().currsize:
            get_engine().dispose()
            get_engine.cache_clear()


app = FastAPI(
    title="GrowthPlatform API", version="0.1.0", lifespan=lifespan, docs_url=None, redoc_url=None
)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "testserver"])


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Content-Security-Policy"] = (
        "default-src 'none'; frame-ancestors 'none'; base-uri 'none'"
    )
    return response


app.include_router(auth_router)
app.include_router(ai_router)
app.include_router(operations_router)
app.include_router(rule_router)
app.include_router(view_router)
app.include_router(commercial_router)
app.include_router(scope_router)
app.include_router(catalogue_router)
app.include_router(followup_router)
app.include_router(crm_router)
app.include_router(quote_router)
app.include_router(booking_router)
app.include_router(capacity_router)
app.include_router(payment_router)
app.include_router(channel_router)
app.include_router(dispatch_router)
app.include_router(whatsapp_router)
app.include_router(social_router)
app.include_router(feedback_router)


@app.exception_handler(SQLAlchemyError)
async def database_error(_request: Request, _exc: SQLAlchemyError):
    logger.warning("database_operation_failed")
    return JSONResponse({"detail": "Database unavailable"}, status_code=503)


@app.exception_handler(RequestValidationError)
async def invalid_request(_request: Request, _exc: RequestValidationError):
    return JSONResponse({"detail": "Invalid request"}, status_code=422)


@app.get("/health/live")
def live() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/health/ready", response_model=None)
def ready() -> JSONResponse:
    try:
        with get_engine().connect() as connection:
            connection.execute(text("SELECT 1"))
    except (SQLAlchemyError, ValueError):
        # Never expose database URLs, provider details or exception text.
        logger.warning("database_readiness_failed")
        return JSONResponse({"status": "unavailable"}, status_code=503)
    return JSONResponse({"status": "ok"})
