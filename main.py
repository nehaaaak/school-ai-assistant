"""
FastAPI application entrypoint.

Registers routes, global exception handlers (every AppException subclass
funnels through one handler via its error_code/status_code/details
attributes — see app/core/exceptions.py), and request timing middleware.
"""

import time
import uuid

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.api.routes import chat, history
from app.core.config import get_settings
from app.core.exceptions import AppException
from app.core.logger import logger

settings = get_settings()

app = FastAPI(
    title="AI School ERP Assistant",
    description="Natural-language assistant over a mock School ERP system.",
    version="1.0.0",
)

app.include_router(chat.router, tags=["chat"])
app.include_router(history.router, tags=["chat"])


@app.middleware("http")
async def request_timing_middleware(request: Request, call_next):
    request_id = str(uuid.uuid4())
    start = time.perf_counter()
    response = await call_next(request)
    duration_ms = int((time.perf_counter() - start) * 1000)
    response.headers["X-Request-ID"] = request_id
    response.headers["X-Process-Time-Ms"] = str(duration_ms)
    logger.info(
        "HTTP request handled",
        extra={
            "request_id": request_id,
            "method": request.method,
            "path": request.url.path,
            "status_code": response.status_code,
            "duration_ms": duration_ms,
        },
    )
    return response


@app.exception_handler(AppException)
async def app_exception_handler(request: Request, exc: AppException) -> JSONResponse:
    logger.error(
        "Application exception",
        extra={"path": request.url.path, "error_code": exc.error_code, "message": exc.message, "details": exc.details},
    )
    return JSONResponse(
        status_code=exc.status_code,
        content={"error": exc.error_code, "message": exc.message, "details": exc.details},
    )


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
    logger.warning("Request validation failed", extra={"path": request.url.path, "errors": exc.errors()})
    return JSONResponse(
        status_code=400,
        content={"error": "validation_error", "message": "Invalid request.", "details": {"errors": exc.errors()}},
    )


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    logger.error("Unhandled exception", extra={"path": request.url.path, "error": str(exc)}, exc_info=True)
    return JSONResponse(status_code=500, content={"error": "internal_error", "message": "An unexpected error occurred."})


@app.get("/", tags=["system"])
async def root():
    return {
        "environment": settings.environment,
        "docs": "/docs",
        "health": "/health",
    }


@app.get("/health", tags=["meta"])
async def health() -> dict:
    return {"status": "ok", "environment": settings.environment}