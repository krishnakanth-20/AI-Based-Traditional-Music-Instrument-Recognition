from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import sessionmaker

from backend.account import router as account_router
from backend.admin import contributor_router, router as admin_router
from backend.auth import router as auth_router
from backend.audio_api import router as audio_router
from backend.config import Settings
from backend.database import create_database_engine
from backend.dataset_api import router as dataset_router
from backend.distributed_limits import RedisRateLimiter, redis_client
from backend.learning_api import router as learning_router
from backend.job_api import router as job_router
from backend.operations_api import router as operations_router
from backend.routes import router
from backend.security import RequestRateLimiter
from threading import BoundedSemaphore


def create_app(settings: Settings | None = None) -> FastAPI:
    if settings is None:
        settings = Settings()

    engine = create_database_engine(settings)
    redis = redis_client(settings) if settings.redis_url.get_secret_value() else None

    @asynccontextmanager
    async def lifespan(_application: FastAPI):
        try:
            yield
        finally:
            if engine is not None:
                engine.dispose()
            if redis is not None:
                redis.close()

    application = FastAPI(title=settings.app_name, docs_url="/docs", lifespan=lifespan)
    application.state.settings = settings
    application.state.login_limiter = RequestRateLimiter("Too many login attempts")
    application.state.account_limiter = RequestRateLimiter("Too many account requests")
    application.state.redis = redis
    for action in ("upload", "predict", "report"):
        kwargs = {"limit": getattr(settings, f"{action}_rate_limit"), "window": settings.rate_limit_window_seconds}
        message = f"Too many {action} requests. Try again later."
        limiter = (
            RedisRateLimiter(redis, f"{settings.queue_namespace}:limits:{action}:", message, **kwargs)
            if redis is not None else RequestRateLimiter(message, **kwargs)
        )
        setattr(application.state, f"{action}_limiter", limiter)
    application.state.predict_slots = BoundedSemaphore(max(1, settings.max_concurrent_predictions))
    application.state.upload_slots = BoundedSemaphore(2)
    application.state.playback_slots = BoundedSemaphore(2)
    application.state.session_factory = sessionmaker(bind=engine) if engine is not None else None
    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["GET", "POST", "PATCH", "DELETE"],
        allow_headers=["Authorization", "Content-Type"],
    )

    @application.exception_handler(RequestValidationError)
    async def validation_error(request: Request, exc: RequestValidationError):
        if request.url.path.startswith("/api/auth/"):
            errors = [
                {"loc": error["loc"], "msg": error["msg"], "type": error["type"]}
                for error in exc.errors()
            ]
            return JSONResponse(status_code=422, content={"detail": errors})
        return await request_validation_exception_handler(request, exc)

    @application.exception_handler(SQLAlchemyError)
    async def database_error(_request: Request, _exc: SQLAlchemyError):
        return JSONResponse(status_code=503, content={"detail": "Database unavailable"})

    application.include_router(router)
    application.include_router(auth_router)
    application.include_router(account_router)
    application.include_router(admin_router)
    application.include_router(contributor_router)
    application.include_router(audio_router)
    application.include_router(learning_router)
    application.include_router(dataset_router)
    application.include_router(operations_router)
    application.include_router(job_router)
    return application


app = create_app()
