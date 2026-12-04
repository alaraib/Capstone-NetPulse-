import time
import traceback
from contextlib import asynccontextmanager
from pathlib import Path
from uuid import uuid4

import structlog
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, PlainTextResponse

from app.config import CORS_ORIGINS
from app.db import database, models
from app.logging_config import SAFE_IDENTIFIER, configure_logging, safe_device_id
from app.routes.auth import router as auth_router
from app.routes.analytics import router as analytics_router
from app.routes.devices import router
from app.services.device_service import (
    DeviceAlreadyExistsError,
    DeviceIpAlreadyExistsError,
    DeviceNotFoundError,
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    configure_logging()
    models.Base.metadata.create_all(bind=database.engine)
    yield


app = FastAPI(title="NetPulse", description="Device monitoring API", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=list(CORS_ORIGINS),
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "X-Request-ID"],
)
logger = structlog.get_logger("netpulse.requests")


@app.middleware("http")
async def request_tracing(request: Request, call_next):
    structlog.contextvars.clear_contextvars()
    provided_id = request.headers.get("X-Request-ID", "")
    request_id = provided_id if SAFE_IDENTIFIER.fullmatch(provided_id) else uuid4().hex
    request.state.request_id = request_id
    structlog.contextvars.bind_contextvars(request_id=request_id)
    start = time.perf_counter()
    status_code = 500
    try:
        response = await call_next(request)
        status_code = response.status_code
        response.headers["X-Request-ID"] = request_id
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        return response
    except Exception as error:
        frames = traceback.extract_tb(error.__traceback__)
        logger.error(
            "request_failed",
            error_type=type(error).__name__,
            stack_trace=[
                {
                    "file": Path(frame.filename).name,
                    "line": frame.lineno,
                    "function": frame.name,
                }
                for frame in frames
            ],
        )
        raise
    finally:
        route = request.scope.get("route")
        logger.info(
            "request_completed",
            method=request.method,
            path=getattr(route, "path", request.url.path),
            status_code=status_code,
            duration_ms=round((time.perf_counter() - start) * 1000, 3),
        )
        structlog.contextvars.clear_contextvars()


@app.exception_handler(DeviceAlreadyExistsError)
async def device_already_exists_handler(
    request: Request, error: DeviceAlreadyExistsError
) -> JSONResponse:
    logger.warning(
        "device_already_exists",
        error_type=type(error).__name__,
        device_id=safe_device_id(error.device_id),
    )
    return JSONResponse(status_code=409, content={"detail": str(error)})


@app.exception_handler(DeviceIpAlreadyExistsError)
async def device_ip_already_exists_handler(
    request: Request, error: DeviceIpAlreadyExistsError
) -> JSONResponse:
    logger.warning(
        "device_ip_already_exists",
        error_type=type(error).__name__,
        device_id="[invalid]",
    )
    return JSONResponse(status_code=409, content={"detail": str(error)})


@app.exception_handler(DeviceNotFoundError)
async def device_not_found_handler(
    request: Request, error: DeviceNotFoundError
) -> JSONResponse:
    logger.warning(
        "device_not_found",
        error_type=type(error).__name__,
        device_id=safe_device_id(error.device_id),
    )
    return JSONResponse(status_code=404, content={"detail": str(error)})


@app.exception_handler(Exception)
async def unexpected_error_handler(
    request: Request, error: Exception
) -> PlainTextResponse:
    return PlainTextResponse(
        "Internal Server Error",
        status_code=500,
        headers={
            "X-Request-ID": request.state.request_id,
            "X-Content-Type-Options": "nosniff",
            "X-Frame-Options": "DENY",
            "Referrer-Policy": "strict-origin-when-cross-origin",
        },
    )


app.include_router(auth_router)
app.include_router(router)
app.include_router(analytics_router)
